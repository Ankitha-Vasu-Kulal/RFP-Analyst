# """
# vector_store/ingest.py
# =======================
# Document ingestion pipeline for the Knowledge Base.

# Reads a document (PDF, DOCX, or TXT), splits it into chunks,
# embeds each chunk using OpenAI text-embedding-3-small, and stores
# the vectors in the FAISS index with metadata.

# Usage (called via POST /api/kb/ingest):
#   result = await ingest_document(
#       file_path   = "/path/to/document.pdf",
#       file_name   = "cbk_portal_case_study.pdf",
#       project_name= "Core Banking Portal",
#       client      = "Karnataka Gramin Bank",
#       sector      = "banking and financial services",
#       technologies= "Java, Spring Boot, Oracle, REST APIs",
#   )

# Or run directly from command line to batch-ingest a folder:
#   python ingest.py --folder ./kb_documents

# Design decisions:
#   - Chunk size: 500 tokens with 50-token overlap.
#     Large enough to preserve context, small enough for precise retrieval.
#   - Overlap: prevents answers from being split across chunk boundaries.
#   - We embed the chunk text directly — no special prefix tricks needed
#     for text-embedding-3-small which handles raw prose well.
#   - Duplicate detection: skip files already in the DB by filename.
# """

# import os
# import re
# import tempfile
# import argparse
# import docx
# import uuid
# import glob
# import asyncio

# from typing import Optional

# from openai import AsyncOpenAI
# from langchain_community.document_loaders import PyPDFLoader
# from database.db import store_kb_document, kb_document_exists
# from vector_store.kb_store import add_chunks
# from config.settings import OPENAI_API_KEY

# # ── Constants ─────────────────────────────────────────────────────────────────

# EMBEDDING_MODEL = "text-embedding-3-small"
# CHUNK_SIZE      = 500    # tokens (approximate — we split by word count × 0.75)
# CHUNK_OVERLAP   = 50     # tokens of overlap between consecutive chunks


# # ── Text extraction ───────────────────────────────────────────────────────────

# def extract_text(file_path: str) -> str:
#     """
#     Extract plain text from PDF, DOCX, or TXT file.
#     Returns the full text as a single string.
#     """
#     ext = os.path.splitext(file_path)[1].lower()

#     if ext == ".pdf":
#         pages = PyPDFLoader(file_path).load()
#         return "\n\n".join(p.page_content for p in pages)

#     elif ext in (".docx", ".doc"):
#         try:
            
#             doc = docx.Document(file_path)
#             return "\n\n".join(p.text for p in doc.paragraphs if p.text.strip())
#         except ImportError:
#             raise RuntimeError(
#                 "python-docx not installed. "
#                 "Run: pip install python-docx --break-system-packages"
#             )

#     elif ext == ".txt":
#         with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
#             return f.read()

#     else:
#         raise ValueError(f"Unsupported file type: {ext}. Use PDF, DOCX, or TXT.")


# # ── Chunking ──────────────────────────────────────────────────────────────────

# def split_into_chunks(text: str, chunk_size: int = CHUNK_SIZE,
#                       overlap: int = CHUNK_OVERLAP) -> list:
#     """
#     Split text into overlapping chunks by approximate token count.

#     We approximate tokens as words × 0.75 (rough but good enough for chunking).
#     Splits at sentence boundaries where possible to preserve readability.

#     Returns a list of text strings.
#     """
#     # Split into sentences first
#     sentences = re.split(r'(?<=[.!?])\s+', text.strip())
#     sentences = [s.strip() for s in sentences if s.strip()]

#     chunks     = []
#     current    = []
#     current_len = 0
#     approx_tokens = lambda s: int(len(s.split()) * 0.75)

#     for sentence in sentences:
#         sent_len = approx_tokens(sentence)

#         if current_len + sent_len > chunk_size and current:
#             chunks.append(" ".join(current))
#             # Keep last `overlap` tokens worth of sentences for context
#             overlap_sents = []
#             overlap_len   = 0
#             for s in reversed(current):
#                 s_len = approx_tokens(s)
#                 if overlap_len + s_len > overlap:
#                     break
#                 overlap_sents.insert(0, s)
#                 overlap_len += s_len
#             current     = overlap_sents
#             current_len = overlap_len

#         current.append(sentence)
#         current_len += sent_len

#     if current:
#         chunks.append(" ".join(current))

#     return [c for c in chunks if len(c.strip()) > 50]


# # ── Embedding ─────────────────────────────────────────────────────────────────

# async def embed_texts(texts: list) -> list:
#     """
#     Embed a list of text strings using OpenAI text-embedding-3-small.
#     Returns a list of float vectors, one per input text.

#     Batches requests in groups of 100 to stay within API limits.
#     Cost: ~$0.00002 per 1000 tokens (~$0.0001 for a 50-page document).
#     """
#     if not OPENAI_API_KEY:
#         raise ValueError("OPENAI_API_KEY not set in .env")

#     client   = AsyncOpenAI(api_key=OPENAI_API_KEY)
#     all_vecs = []
#     batch_size = 100

#     for i in range(0, len(texts), batch_size):
#         batch    = texts[i : i + batch_size]
#         response = await client.embeddings.create(
#             model=EMBEDDING_MODEL,
#             input=batch,
#         )
#         vecs = [item.embedding for item in response.data]
#         all_vecs.extend(vecs)

#     return all_vecs


# # ── Main ingestion function ───────────────────────────────────────────────────

# async def ingest_document(
#     file_path:    str,
#     file_name:    str,
#     project_name: Optional[str] = None,
#     client:       Optional[str] = None,
#     sector:       Optional[str] = None,
#     technologies: Optional[str] = None,
#     force:        bool = False,
# ) -> dict:
#     """
#     Full ingestion pipeline for one document.

#     Args:
#       file_path:    absolute path to the file on disk
#       file_name:    display name (used for dedup check)
#       project_name: e.g. "Land Records Portal"
#       client:       e.g. "Government of Telangana"
#       sector:       e.g. "government and public sector"
#       technologies: comma-separated e.g. "Java, Spring Boot, Oracle"
#       force:        if True, re-ingest even if filename already in DB

#     Returns dict with:
#       doc_id, file_name, chunk_count, status ("ingested" or "skipped")

#     Called by: POST /api/kb/ingest
#     """
#     # Dedup check
#     if not force and kb_document_exists(file_name):
#         return {
#             "status":     "skipped",
#             "reason":     f"{file_name} already in KB. Use force=true to re-ingest.",
#             "file_name":  file_name,
#             "chunk_count": 0,
#         }

#     # Step 1 — Extract text
#     text = extract_text(file_path)
#     if not text.strip():
#         return {
#             "status":     "error",
#             "reason":     "Could not extract any text from the document.",
#             "file_name":  file_name,
#             "chunk_count": 0,
#         }

#     # Step 2 — Split into chunks
#     chunks = split_into_chunks(text)
#     if not chunks:
#         return {
#             "status":     "error",
#             "reason":     "Document was too short to produce any chunks.",
#             "file_name":  file_name,
#             "chunk_count": 0,
#         }

#     # Step 3 — Embed all chunks
#     embeddings = await embed_texts(chunks)

#     # Step 4 — Store in FAISS with metadata
#     # We need a doc_id before storing so metadata links back to the DB row
    
#     doc_id = str(uuid.uuid4())

#     metadata_list = [
#         {
#             "doc_id":       doc_id,
#             "chunk_index":  i,
#             "text":         chunk,
#             "file_name":    file_name,
#             "project_name": project_name or "",
#             "client":       client or "",
#             "sector":       sector or "",
#             "technologies": technologies or "",
#         }
#         for i, chunk in enumerate(chunks)
#     ]

#     total_chunks = add_chunks(embeddings, metadata_list)

#     # Step 5 — Record in SQLite
#     stored_id = store_kb_document(
#         file_name=file_name,
#         project_name=project_name,
#         client=client,
#         sector=sector,
#         technologies=technologies,
#         chunk_count=len(chunks),
#     )

#     print(f"[KB INGEST] {file_name} → {len(chunks)} chunks | "
#           f"total in index: {total_chunks}")

#     return {
#         "status":      "ingested",
#         "doc_id":      stored_id,
#         "file_name":   file_name,
#         "chunk_count": len(chunks),
#         "total_chunks_in_index": total_chunks,
#     }


# # ── CLI batch ingestion ───────────────────────────────────────────────────────

# async def ingest_folder(folder_path: str, force: bool = False):
#     """
#     Ingest all PDF/DOCX/TXT files in a folder.
#     Run from command line:
#       python -m vector_store.ingest --folder ./kb_documents
#     """
    
#     patterns = ["*.pdf", "*.docx", "*.txt"]
#     files    = []
#     for pattern in patterns:
#         files.extend(glob.glob(os.path.join(folder_path, pattern)))

#     if not files:
#         print(f"No documents found in {folder_path}")
#         return

#     print(f"Found {len(files)} documents to ingest")
#     for file_path in files:
#         file_name = os.path.basename(file_path)
#         result    = await ingest_document(
#             file_path=file_path,
#             file_name=file_name,
#             force=force,
#         )
#         status = result["status"]
#         chunks = result.get("chunk_count", 0)
#         print(f"  [{status}] {file_name} — {chunks} chunks")


# if __name__ == "__main__":

#     parser = argparse.ArgumentParser(description="Ingest documents into KB")
#     parser.add_argument("--folder", required=True, help="Folder containing documents")
#     parser.add_argument("--force",  action="store_true", help="Re-ingest existing docs")
#     args = parser.parse_args()

#     asyncio.run(ingest_folder(args.folder, force=args.force))


"""
vector_store/ingest.py
=======================
Document ingestion pipeline for the Knowledge Base.

Reads a document (PDF, DOCX, or TXT), splits it into chunks,
embeds each chunk using OpenAI text-embedding-3-small, and stores
the vectors in the FAISS index with metadata.

BUG FIX (critical):
  Previously, ingest_document() generated doc_id locally and stored it
  in FAISS metadata, then called store_kb_document() which generated a
  SECOND uuid internally — meaning FAISS and SQLite had different IDs for
  the same document. This broke remove_doc() completely and made it
  impossible to correlate FAISS chunks back to SQLite rows.

  Fix: store_kb_document() now accepts an explicit doc_id parameter.
  The same UUID is used in both FAISS metadata and the SQLite row.
"""

import os
import re
import tempfile
import argparse
import docx
import uuid
import glob
import asyncio

from typing import Optional

from openai import AsyncOpenAI
from langchain_community.document_loaders import PyPDFLoader
from database.db import store_kb_document, kb_document_exists
from vector_store.kb_store import add_chunks
from config.settings import OPENAI_API_KEY

# ── Constants ─────────────────────────────────────────────────────────────────

EMBEDDING_MODEL = "text-embedding-3-small"
CHUNK_SIZE      = 500    # tokens (approximate — we split by word count × 0.75)
CHUNK_OVERLAP   = 50     # tokens of overlap between consecutive chunks


# ── Text extraction ───────────────────────────────────────────────────────────

def extract_text(file_path: str) -> str:
    """
    Extract plain text from PDF, DOCX, or TXT file.
    Returns the full text as a single string.
    """
    ext = os.path.splitext(file_path)[1].lower()

    if ext == ".pdf":
        pages = PyPDFLoader(file_path).load()
        return "\n\n".join(p.page_content for p in pages)

    elif ext in (".docx", ".doc"):
        try:
            doc = docx.Document(file_path)
            return "\n\n".join(p.text for p in doc.paragraphs if p.text.strip())
        except ImportError:
            raise RuntimeError(
                "python-docx not installed. "
                "Run: pip install python-docx --break-system-packages"
            )

    elif ext == ".txt":
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()

    else:
        raise ValueError(f"Unsupported file type: {ext}. Use PDF, DOCX, or TXT.")


# ── Chunking ──────────────────────────────────────────────────────────────────

def split_into_chunks(text: str, chunk_size: int = CHUNK_SIZE,
                      overlap: int = CHUNK_OVERLAP) -> list:
    """
    Split text into overlapping chunks by approximate token count.

    We approximate tokens as words × 0.75 (rough but good enough for chunking).
    Splits at sentence boundaries where possible to preserve readability.

    Returns a list of text strings.
    """
    sentences = re.split(r'(?<=[.!?])\s+', text.strip())
    sentences = [s.strip() for s in sentences if s.strip()]

    chunks      = []
    current     = []
    current_len = 0
    approx_tokens = lambda s: int(len(s.split()) * 0.75)

    for sentence in sentences:
        sent_len = approx_tokens(sentence)

        if current_len + sent_len > chunk_size and current:
            chunks.append(" ".join(current))
            overlap_sents = []
            overlap_len   = 0
            for s in reversed(current):
                s_len = approx_tokens(s)
                if overlap_len + s_len > overlap:
                    break
                overlap_sents.insert(0, s)
                overlap_len += s_len
            current     = overlap_sents
            current_len = overlap_len

        current.append(sentence)
        current_len += sent_len

    if current:
        chunks.append(" ".join(current))

    return [c for c in chunks if len(c.strip()) > 50]


# ── Embedding ─────────────────────────────────────────────────────────────────

async def embed_texts(texts: list) -> list:
    """
    Embed a list of text strings using OpenAI text-embedding-3-small.
    Returns a list of float vectors, one per input text.

    Batches requests in groups of 100 to stay within API limits.
    """
    if not OPENAI_API_KEY:
        raise ValueError("OPENAI_API_KEY not set in .env")

    client     = AsyncOpenAI(api_key=OPENAI_API_KEY)
    all_vecs   = []
    batch_size = 100

    for i in range(0, len(texts), batch_size):
        batch    = texts[i : i + batch_size]
        response = await client.embeddings.create(
            model=EMBEDDING_MODEL,
            input=batch,
        )
        vecs = [item.embedding for item in response.data]
        all_vecs.extend(vecs)

    return all_vecs


# ── Main ingestion function ───────────────────────────────────────────────────

async def ingest_document(
    file_path:    str,
    file_name:    str,
    project_name: Optional[str] = None,
    client:       Optional[str] = None,
    sector:       Optional[str] = None,
    technologies: Optional[str] = None,
    force:        bool = False,
) -> dict:
    """
    Full ingestion pipeline for one document.

    Args:
      file_path:    absolute path to the file on disk
      file_name:    display name (used for dedup check)
      project_name: e.g. "Land Records Portal"
      client:       e.g. "Government of Telangana"
      sector:       e.g. "government and public sector"
      technologies: comma-separated e.g. "Java, Spring Boot, Oracle"
      force:        if True, re-ingest even if filename already in DB

    Returns dict with:
      doc_id, file_name, chunk_count, status ("ingested" or "skipped")
    """
    # Dedup check
    if not force and kb_document_exists(file_name):
        return {
            "status":      "skipped",
            "reason":      f"{file_name} already in KB. Use force=true to re-ingest.",
            "file_name":   file_name,
            "chunk_count": 0,
        }

    # Step 1 — Extract text
    text = extract_text(file_path)
    if not text.strip():
        return {
            "status":      "error",
            "reason":      "Could not extract any text from the document.",
            "file_name":   file_name,
            "chunk_count": 0,
        }

    # Step 2 — Split into chunks
    chunks = split_into_chunks(text)
    if not chunks:
        return {
            "status":      "error",
            "reason":      "Document was too short to produce any chunks.",
            "file_name":   file_name,
            "chunk_count": 0,
        }

    # Step 3 — Embed all chunks
    embeddings = await embed_texts(chunks)

    # Step 4 — Generate ONE doc_id used by BOTH FAISS and SQLite.
    # ── FIX: previously doc_id was created here but store_kb_document()
    #    generated its own UUID internally, so the two layers stored
    #    different IDs for the same document — breaking remove_doc() and
    #    making it impossible to correlate FAISS chunks back to SQLite.
    doc_id = str(uuid.uuid4())

    # Step 5 — Store vectors in FAISS with full metadata
    metadata_list = [
        {
            "doc_id":       doc_id,       # same UUID as SQLite row
            "chunk_index":  i,
            "text":         chunk,
            "file_name":    file_name,
            "project_name": project_name or "",
            "client":       client or "",
            "sector":       sector or "",
            "technologies": technologies or "",
        }
        for i, chunk in enumerate(chunks)
    ]

    total_chunks = add_chunks(embeddings, metadata_list)

    # Step 6 — Record in SQLite using the SAME doc_id
    # ── FIX: pass doc_id explicitly so SQLite row matches FAISS metadata
    store_kb_document(
        doc_id=doc_id,
        file_name=file_name,
        project_name=project_name,
        client=client,
        sector=sector,
        technologies=technologies,
        chunk_count=len(chunks),
    )

    print(f"[KB INGEST] {file_name} → {len(chunks)} chunks | "
          f"doc_id={doc_id} | total in index: {total_chunks}")

    return {
        "status":                "ingested",
        "doc_id":                doc_id,
        "file_name":             file_name,
        "chunk_count":           len(chunks),
        "total_chunks_in_index": total_chunks,
    }


# ── CLI batch ingestion ───────────────────────────────────────────────────────

async def ingest_folder(folder_path: str, force: bool = False):
    """
    Ingest all PDF/DOCX/TXT files in a folder.
    Run from command line:
      python -m vector_store.ingest --folder ./kb_documents
    """
    patterns = ["*.pdf", "*.docx", "*.txt"]
    files    = []
    for pattern in patterns:
        files.extend(glob.glob(os.path.join(folder_path, pattern)))

    if not files:
        print(f"No documents found in {folder_path}")
        return

    print(f"Found {len(files)} documents to ingest")
    for file_path in files:
        file_name = os.path.basename(file_path)
        result    = await ingest_document(
            file_path=file_path,
            file_name=file_name,
            force=force,
        )
        status = result["status"]
        chunks = result.get("chunk_count", 0)
        print(f"  [{status}] {file_name} — {chunks} chunks")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ingest documents into KB")
    parser.add_argument("--folder", required=True, help="Folder containing documents")
    parser.add_argument("--force",  action="store_true", help="Re-ingest existing docs")
    args = parser.parse_args()

    asyncio.run(ingest_folder(args.folder, force=args.force))