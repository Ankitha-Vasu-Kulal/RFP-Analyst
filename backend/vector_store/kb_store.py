# """
# vector_store/kb_store.py
# =========================
# FAISS index management for the Knowledge Base.

# Responsibilities:
#   - Initialise a new FAISS index if none exists
#   - Add embedding vectors with metadata
#   - Search for top-k nearest neighbours to a query vector
#   - Save and load the index from disk
#   - Remove vectors belonging to a specific doc_id

# Why FAISS?
#   Local, free, no hosted DB needed, works offline.
#   For a KB of a few hundred documents it's more than fast enough.
#   Upgrade path: swap for Pinecone/Weaviate when KB grows beyond ~100k chunks.

# Index design:
#   We use IndexFlatIP (inner product) with normalised vectors.
#   Normalising + inner product = cosine similarity, which works best
#   for semantic search on text embeddings.

# Metadata storage:
#   FAISS stores only float vectors — no metadata.
#   We store a parallel list of metadata dicts (chunk_metadata) that maps
#   1-to-1 with the FAISS index positions.
#   Both are saved to disk together as a pickle file.
# """

# import os
# import pickle
# import numpy as np
# from typing import List, Dict, Optional
# import faiss

# # FAISS is imported lazily so the server starts even if faiss-cpu
# # is not yet installed — the KB endpoints will return a clear error.
# try:
#     FAISS_AVAILABLE = True
# except ImportError:
#     FAISS_AVAILABLE = False


# # ── Constants ─────────────────────────────────────────────────────────────────

# EMBEDDING_DIM  = 1536          # text-embedding-3-small output dimension
# INDEX_PATH     = os.getenv("KB_INDEX_PATH", "kb_index.pkl")
# # The pickle file stores: {"index": faiss.Index, "metadata": list[dict]}


# # ── Index lifecycle ───────────────────────────────────────────────────────────

# def _check_faiss():
#     if not FAISS_AVAILABLE:
#         raise RuntimeError(
#             "faiss-cpu is not installed. "
#             "Run: pip install faiss-cpu --break-system-packages"
#         )


# def load_index() -> tuple:
#     """
#     Load the FAISS index and metadata list from disk.
#     Returns (index, metadata_list).
#     Creates a fresh empty index if the file does not exist yet.
#     """
#     _check_faiss()

#     if os.path.exists(INDEX_PATH):
#         with open(INDEX_PATH, "rb") as f:
#             data = pickle.load(f)
#         return data["index"], data["metadata"]

#     # First run — create empty index
#     index = faiss.IndexFlatIP(EMBEDDING_DIM)
#     return index, []


# def save_index(index, metadata: list) -> None:
#     """Save the FAISS index and metadata list to disk."""
#     _check_faiss()
#     with open(INDEX_PATH, "wb") as f:
#         pickle.dump({"index": index, "metadata": metadata}, f)


# def index_exists() -> bool:
#     """Return True if a KB index file exists on disk."""
#     return os.path.exists(INDEX_PATH)


# def index_stats() -> dict:
#     """Return basic stats about the current index without loading vectors."""
#     if not index_exists():
#         return {"exists": False, "total_chunks": 0, "index_path": INDEX_PATH}
#     _check_faiss()
#     index, metadata = load_index()
#     return {
#         "exists":        True,
#         "total_chunks":  index.ntotal,
#         "total_docs":    len(set(m["doc_id"] for m in metadata)),
#         "index_path":    os.path.abspath(INDEX_PATH),
#     }


# # ── Add vectors ───────────────────────────────────────────────────────────────

# def add_chunks(embeddings: List[List[float]], metadata_list: List[dict]) -> int:
#     """
#     Add a batch of embedding vectors to the index with their metadata.

#     Args:
#       embeddings:     list of float vectors, each of length EMBEDDING_DIM
#       metadata_list:  list of dicts, one per embedding, containing at minimum:
#                         doc_id, chunk_index, text, file_name, project_name,
#                         client, sector, technologies

#     Returns: total number of chunks now in the index.

#     Each vector is L2-normalised before insertion so that inner product
#     search gives cosine similarity scores in the range [0, 1].
#     """
#     _check_faiss()
#     index, existing_meta = load_index()

#     vectors = np.array(embeddings, dtype="float32")
#     # L2-normalise so inner product = cosine similarity
#     faiss.normalize_L2(vectors)

#     index.add(vectors)
#     existing_meta.extend(metadata_list)

#     save_index(index, existing_meta)
#     return index.ntotal


# # ── Search ────────────────────────────────────────────────────────────────────

# def search(query_embedding: List[float], top_k: int = 10) -> List[dict]:
#     """
#     Find the top-k most similar chunks to a query embedding.

#     Args:
#       query_embedding: float vector of length EMBEDDING_DIM
#       top_k:           number of results to return

#     Returns: list of metadata dicts, each with an added "score" field (0-1).
#              Sorted by score descending. Empty list if index has no vectors.

#     Called by: functions/kb_matcher.py → run_kb_matcher()
#     """
#     _check_faiss()
#     index, metadata = load_index()

#     if index.ntotal == 0:
#         return []

#     query = np.array([query_embedding], dtype="float32")
#     faiss.normalize_L2(query)

#     k      = min(top_k, index.ntotal)
#     scores, indices = index.search(query, k)

#     results = []
#     for score, idx in zip(scores[0], indices[0]):
#         if idx == -1:
#             continue
#         result = dict(metadata[idx])
#         result["score"] = round(float(score), 4)
#         results.append(result)

#     return sorted(results, key=lambda x: x["score"], reverse=True)


# # ── Remove ────────────────────────────────────────────────────────────────────

# def remove_doc(doc_id: str) -> int:
#     """
#     Remove all chunks belonging to a specific doc_id from the index.

#     FAISS IndexFlatIP does not support in-place deletion.
#     Strategy: rebuild the index excluding the target doc_id's vectors.
#     This is acceptable for a KB of a few hundred documents.

#     Returns: number of chunks removed.
#     """
#     _check_faiss()
#     index, metadata = load_index()

#     # Separate chunks to keep vs remove
#     keep_meta    = [m for m in metadata if m["doc_id"] != doc_id]
#     removed_count = len(metadata) - len(keep_meta)

#     if removed_count == 0:
#         return 0

#     # Rebuild index with only the kept chunks
#     new_index = faiss.IndexFlatIP(EMBEDDING_DIM)

#     if keep_meta:
#         # Re-fetch the vectors by reconstructing from index
#         # IndexFlatIP supports reconstruct() for stored vectors
#         keep_positions = [i for i, m in enumerate(metadata) if m["doc_id"] != doc_id]
#         vectors = np.array(
#             [index.reconstruct(pos) for pos in keep_positions],
#             dtype="float32"
#         )
#         new_index.add(vectors)

#     save_index(new_index, keep_meta)
#     return removed_count
"""
vector_store/kb_store.py
=========================
FAISS index management for the Knowledge Base.

Responsibilities:
  - Initialise a new FAISS index if none exists
  - Add embedding vectors with metadata
  - Search for top-k nearest neighbours to a query vector
  - Save and load the index from disk
  - Remove vectors belonging to a specific doc_id

Why FAISS?
  Local, free, no hosted DB needed, works offline.
  For a KB of a few hundred documents it's more than fast enough.
  Upgrade path: swap for Pinecone/Weaviate when KB grows beyond ~100k chunks.

Index design:
  We use IndexFlatIP (inner product) with normalised vectors.
  Normalising + inner product = cosine similarity, which works best
  for semantic search on text embeddings.

Metadata storage:
  FAISS stores only float vectors — no metadata.
  We store a parallel list of metadata dicts (chunk_metadata) that maps
  1-to-1 with the FAISS index positions.

Storage format (BUG FIX applied):
  Previously the code used pickle to serialise the entire faiss.Index
  object alongside metadata in a single .pkl file. This is fragile:
    - faiss Index objects are not always safely picklable across versions
    - The whole file is rewritten on every add, which is slow and
      risks corruption if the process is killed mid-write

  Fix: use faiss.write_index() / faiss.read_index() for the index
  (the native, safe format) and a separate JSON file for metadata.
  Both files are written atomically via a temp file + rename.
"""

import os
import json
import tempfile
import numpy as np
from typing import List

import faiss

try:
    FAISS_AVAILABLE = True
except ImportError:
    FAISS_AVAILABLE = False


# ── Constants ─────────────────────────────────────────────────────────────────

EMBEDDING_DIM  = 1536
INDEX_DIR      = os.getenv("KB_INDEX_DIR", ".")          # directory for index files
INDEX_PATH     = os.path.join(INDEX_DIR, "kb_index.faiss")
META_PATH      = os.path.join(INDEX_DIR, "kb_meta.json")

# Legacy pickle path — checked at startup to auto-migrate old installs
LEGACY_PKL     = os.path.join(INDEX_DIR, "kb_index.pkl")


# ── FAISS availability guard ──────────────────────────────────────────────────

def _check_faiss():
    if not FAISS_AVAILABLE:
        raise RuntimeError(
            "faiss-cpu is not installed. "
            "Run: pip install faiss-cpu --break-system-packages"
        )


# ── Index lifecycle ───────────────────────────────────────────────────────────

def _migrate_legacy_pickle():
    """
    One-time migration: if the old kb_index.pkl exists but the new
    kb_index.faiss does not, load the pickle and re-save in the new format.
    Safe to call on every startup — does nothing if already migrated.
    """
    if os.path.exists(INDEX_PATH) or not os.path.exists(LEGACY_PKL):
        return

    print("[KB_STORE] Migrating legacy pickle to native FAISS format...")
    try:
        import pickle
        with open(LEGACY_PKL, "rb") as f:
            data = pickle.load(f)
        index    = data.get("index")
        metadata = data.get("metadata", [])
        if index is not None:
            _save_index(index, metadata)
            os.rename(LEGACY_PKL, LEGACY_PKL + ".migrated")
            print(f"[KB_STORE] Migration complete — {len(metadata)} chunks moved")
    except Exception as e:
        print(f"[KB_STORE] Legacy migration failed (non-fatal): {e}")


def load_index() -> tuple:
    """
    Load the FAISS index and metadata list from disk.
    Returns (index, metadata_list).
    Creates a fresh empty index if no files exist yet.
    """
    _check_faiss()
    _migrate_legacy_pickle()

    if os.path.exists(INDEX_PATH) and os.path.exists(META_PATH):
        index = faiss.read_index(INDEX_PATH)
        with open(META_PATH, "r", encoding="utf-8") as f:
            metadata = json.load(f)
        return index, metadata

    # First run — create empty index
    index = faiss.IndexFlatIP(EMBEDDING_DIM)
    return index, []


def _save_index(index, metadata: list) -> None:
    """
    Save the FAISS index and metadata to disk atomically.

    Uses a write-to-temp + rename pattern so a crash mid-write never
    leaves a corrupted index file behind.
    """
    _check_faiss()

    # Ensure the index directory exists
    os.makedirs(INDEX_DIR, exist_ok=True)

    # Write FAISS index via temp file
    tmp_idx = INDEX_PATH + ".tmp"
    faiss.write_index(index, tmp_idx)
    os.replace(tmp_idx, INDEX_PATH)

    # Write metadata JSON via temp file
    tmp_meta = META_PATH + ".tmp"
    with open(tmp_meta, "w", encoding="utf-8") as f:
        json.dump(metadata, f, ensure_ascii=False)
    os.replace(tmp_meta, META_PATH)


# Keep the public name consistent with what kb_routes.py calls
def save_index(index, metadata: list) -> None:
    _save_index(index, metadata)


def index_exists() -> bool:
    """
    Return True only if BOTH the index file and metadata file exist.
    Previously checked only the .pkl path, which could return True
    even when the index was empty or corrupted.
    """
    return os.path.exists(INDEX_PATH) and os.path.exists(META_PATH)


def index_stats() -> dict:
    """Return basic stats about the current index without loading vectors."""
    if not index_exists():
        return {
            "exists":       False,
            "total_chunks": 0,
            "index_path":   os.path.abspath(INDEX_PATH),
        }
    _check_faiss()
    index, metadata = load_index()
    return {
        "exists":      True,
        "total_chunks": index.ntotal,
        "total_docs":   len(set(m["doc_id"] for m in metadata)),
        "index_path":   os.path.abspath(INDEX_PATH),
    }


# ── Add vectors ───────────────────────────────────────────────────────────────

def add_chunks(embeddings: List[List[float]], metadata_list: List[dict]) -> int:
    """
    Add a batch of embedding vectors to the index with their metadata.

    Args:
      embeddings:     list of float vectors, each of length EMBEDDING_DIM
      metadata_list:  list of dicts, one per embedding. Must contain at minimum:
                        doc_id, chunk_index, text, file_name, project_name,
                        client, sector, technologies
                      doc_id must be the SAME value stored in SQLite kb_documents
                      so that remove_doc() can filter correctly.

    Returns: total number of chunks now in the index.
    """
    _check_faiss()
    index, existing_meta = load_index()

    vectors = np.array(embeddings, dtype="float32")
    faiss.normalize_L2(vectors)   # cosine similarity via inner product

    index.add(vectors)
    existing_meta.extend(metadata_list)

    _save_index(index, existing_meta)
    return index.ntotal


# ── Search ────────────────────────────────────────────────────────────────────

def search(query_embedding: List[float], top_k: int = 10) -> List[dict]:
    """
    Find the top-k most similar chunks to a query embedding.

    Args:
      query_embedding: float vector of length EMBEDDING_DIM
      top_k:           number of results to return

    Returns: list of metadata dicts each with an added "score" field (0–1),
             sorted by score descending. Empty list if index has no vectors.
    """
    _check_faiss()
    index, metadata = load_index()

    if index.ntotal == 0:
        return []

    query = np.array([query_embedding], dtype="float32")
    faiss.normalize_L2(query)

    k               = min(top_k, index.ntotal)
    scores, indices = index.search(query, k)

    results = []
    for score, idx in zip(scores[0], indices[0]):
        if idx == -1:
            continue
        result          = dict(metadata[idx])
        result["score"] = round(float(score), 4)
        results.append(result)

    return sorted(results, key=lambda x: x["score"], reverse=True)


# ── Remove ────────────────────────────────────────────────────────────────────

def remove_doc(doc_id: str) -> int:
    """
    Remove all chunks belonging to a specific doc_id from the index.

    FAISS IndexFlatIP does not support in-place deletion.
    Strategy: rebuild the index excluding the target doc_id's vectors.
    This is acceptable for a KB of a few hundred documents.

    Returns: number of chunks removed.

    NOTE: this works correctly only when doc_id in metadata matches the
    doc_id stored in SQLite (guaranteed by the ingest.py fix).
    """
    _check_faiss()
    index, metadata = load_index()

    keep_meta     = [m for m in metadata if m["doc_id"] != doc_id]
    removed_count = len(metadata) - len(keep_meta)

    if removed_count == 0:
        return 0

    new_index = faiss.IndexFlatIP(EMBEDDING_DIM)

    if keep_meta:
        keep_positions = [i for i, m in enumerate(metadata) if m["doc_id"] != doc_id]
        vectors = np.array(
            [index.reconstruct(pos) for pos in keep_positions],
            dtype="float32"
        )
        new_index.add(vectors)

    _save_index(new_index, keep_meta)
    return removed_count