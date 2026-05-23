# """
# routes/kb_routes.py
# ====================
# Knowledge Base endpoints.

# Endpoints:
#   POST /api/kb/ingest          — upload and ingest a document into the KB
#   GET  /api/kb/documents       — list all documents currently in the KB
#   DELETE /api/kb/documents/{doc_id} — remove a document from the KB
#   POST /api/kb/match/{rfp_id}  — find top matching past projects for an RFP
#   GET  /api/kb/stats           — KB index stats (total chunks, total docs)
# """

# import json
# import os
# import tempfile
# import time
# from typing import Optional

# from fastapi import APIRouter, File, Form, HTTPException, UploadFile
# from fastapi.responses import JSONResponse

# from database.db import fetch_rfp, fetch_kb_documents, delete_kb_document
# from functions.kb_matcher import run_kb_matcher
# from vector_store.ingest import ingest_document
# from vector_store.kb_store import index_stats, remove_doc
# from utils.llm import get_callbacks, get_llm
# from config.settings import MODEL_NAME

# router = APIRouter()


# # ── Ingest ────────────────────────────────────────────────────────────────────

# @router.post("/kb/ingest")
# async def ingest_kb_document(
#     file:         UploadFile = File(...),
#     project_name: Optional[str] = Form(None),
#     client:       Optional[str] = Form(None),
#     sector:       Optional[str] = Form(None),
#     technologies: Optional[str] = Form(None),
#     force:        bool = Form(False),
# ):
#     """
#     Upload a document and ingest it into the knowledge base.

#     The document is chunked, embedded, and stored in the FAISS index.
#     Metadata (project name, client, sector, technologies) is stored in SQLite.

#     Accepted formats: PDF, DOCX, TXT

#     Form fields (all optional except file):
#       project_name  — e.g. "Land Records Portal"
#       client        — e.g. "Government of Telangana"
#       sector        — e.g. "government and public sector"
#       technologies  — comma-separated e.g. "Java, Spring Boot, Oracle"
#       force         — set to true to re-ingest an already-ingested file

#     This is the one-time setup step. Run once per document.
#     After this, POST /api/kb/match/{rfp_id} will find this document.
#     """
#     start_time = time.time()

#     # Write upload to a temp file (ingest_document needs a file path)
#     suffix  = os.path.splitext(file.filename)[1]
#     content = await file.read()

#     with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
#         tmp.write(content)
#         tmp_path = tmp.name

#     try:
#         result = await ingest_document(
#             file_path=tmp_path,
#             file_name=file.filename,
#             project_name=project_name,
#             client=client,
#             sector=sector,
#             technologies=technologies,
#             force=force,
#         )
#     finally:
#         os.unlink(tmp_path)

#     elapsed = round(time.time() - start_time, 2)

#     if result["status"] == "error":
#         raise HTTPException(422, result["reason"])

#     return JSONResponse({
#         **result,
#         "processing_time_seconds": elapsed,
#         "tip": (
#             "Document is now searchable. "
#             "Run POST /api/kb/match/{rfp_id} after analysing an RFP to find matches."
#         )
#     })


# # ── List documents ────────────────────────────────────────────────────────────

# @router.get("/kb/documents")
# def list_kb_documents():
#     """
#     List all documents currently in the knowledge base.

#     Returns metadata for each document: name, project, client, sector,
#     technologies, chunk count, and ingestion timestamp.
#     """
#     docs  = fetch_kb_documents()
#     stats = index_stats()

#     return JSONResponse({
#         "total_documents": len(docs),
#         "total_chunks":    stats.get("total_chunks", 0),
#         "documents":       docs,
#         "tip": (
#             "Add more documents via POST /api/kb/ingest. "
#             "The more past projects you add, the better the KB Matcher works."
#         ) if docs else (
#             "Knowledge base is empty. Upload past project documents to get started."
#         )
#     })


# # ── Delete document ───────────────────────────────────────────────────────────

# @router.delete("/kb/documents/{doc_id}")
# def remove_kb_document(doc_id: str):
#     """
#     Remove a document from the knowledge base.

#     Deletes both the FAISS vectors and the SQLite metadata row.
#     This rebuilds the FAISS index in-place — acceptable for small KBs.
#     """
#     # Remove from FAISS index
#     chunks_removed = remove_doc(doc_id)

#     # Remove from SQLite
#     db_removed = delete_kb_document(doc_id)

#     if not db_removed and chunks_removed == 0:
#         raise HTTPException(404, f"Document not found: {doc_id}")

#     return JSONResponse({
#         "success":        True,
#         "doc_id":         doc_id,
#         "chunks_removed": chunks_removed,
#     })


# # ── Match ─────────────────────────────────────────────────────────────────────

# @router.post("/kb/match/{rfp_id}")
# async def match_kb(rfp_id: str):
#     """
#     Find the most relevant past projects from the KB for a given RFP.

#     Flow:
#       1. Fetch RFP summary from DB
#       2. Embed the RFP's scope + tech requirements
#       3. Search FAISS for top similar chunks
#       4. Group by document, deduplicate
#       5. LLM call to rank and explain relevance
#       6. Return ranked matches

#     Prerequisites:
#       - RFP must have been analysed (POST /api/summarize)
#       - KB must have at least one document (POST /api/kb/ingest)

#     This runs after Gate 1 (bid decision = BID).
#     The matches returned here are used by the Proposal Generator
#     as evidence sections in Phase 3.
#     """
#     start_time = time.time()
#     callbacks  = get_callbacks()
#     llm        = get_llm(callbacks=callbacks)

#     # Fetch RFP summary
#     rfp_row = fetch_rfp(rfp_id)
#     if not rfp_row:
#         raise HTTPException(404, f"RFP not found: {rfp_id}")
#     if not rfp_row["summary_json"]:
#         raise HTTPException(
#             202,
#             f"RFP {rfp_id} is still being analysed. Try again in a moment."
#         )

#     summary = json.loads(rfp_row["summary_json"])

#     # Run the matcher
#     try:
#         result = await run_kb_matcher(summary, llm, callbacks)
#     except Exception as e:
#         raise HTTPException(500, f"KB Matcher failed: {str(e)}")

#     elapsed = round(time.time() - start_time, 2)

#     return JSONResponse({
#         "rfp_id":           rfp_id,
#         "matches":          result["matches"],
#         "total_searched":   result.get("total_searched", 0),
#         "kb_empty":         result.get("kb_empty", False),
#         "message":          result.get("message"),
#         "metadata": {
#             "model_used":              MODEL_NAME,
#             "processing_time_seconds": elapsed,
#             "llm_calls":               1,
#         }
#     })


# # ── Stats ─────────────────────────────────────────────────────────────────────

# @router.get("/kb/stats")
# def kb_stats():
#     """
#     Return KB index statistics.
#     Quick health check — how many chunks and documents are indexed.
#     """
#     stats = index_stats()
#     docs  = fetch_kb_documents()

#     return JSONResponse({
#         **stats,
#         "documents": [
#             {
#                 "file_name":    d["file_name"],
#                 "project_name": d["project_name"],
#                 "client":       d["client"],
#                 "sector":       d["sector"],
#                 "chunk_count":  d["chunk_count"],
#             }
#             for d in docs
#         ]
#     })
# """
# routes/kb_routes.py
# ====================
# Knowledge Base endpoints.

# Endpoints:
#   POST /api/kb/ingest          — upload and ingest a document into the KB
#   GET  /api/kb/documents       — list all documents currently in the KB
#   DELETE /api/kb/documents/{doc_id} — remove a document from the KB
#   POST /api/kb/match/{rfp_id}  — find top matching past projects for an RFP
#   GET  /api/kb/stats           — KB index stats (total chunks, total docs)
# """

# import json
# import os
# import tempfile
# import time
# from typing import Optional

# from fastapi import APIRouter, File, Form, HTTPException, UploadFile
# from fastapi.responses import JSONResponse

# from database.db import (
#     fetch_rfp, fetch_kb_documents, delete_kb_document,
#     store_kb_approval, fetch_kb_approval,
# )
# from functions.kb_matcher import run_kb_matcher
# from agents.kb_chat_agent import run_kb_chat
# from vector_store.ingest import ingest_document
# from vector_store.kb_store import index_stats, remove_doc, search
# from utils.llm import get_callbacks, get_llm
# from config.settings import MODEL_NAME

# from pydantic import BaseModel
# from typing import List, Optional

# router = APIRouter()


# class KBChatRequest(BaseModel):
#     message:         str
#     current_matches: list
#     history:         List[dict] = []


# class KBApproveRequest(BaseModel):
#     approved_refs: list


# # ── Ingest ────────────────────────────────────────────────────────────────────

# @router.post("/kb/ingest")
# async def ingest_kb_document(
#     file:         UploadFile = File(...),
#     project_name: Optional[str] = Form(None),
#     client:       Optional[str] = Form(None),
#     sector:       Optional[str] = Form(None),
#     technologies: Optional[str] = Form(None),
#     force:        bool = Form(False),
# ):
#     """
#     Upload a document and ingest it into the knowledge base.

#     The document is chunked, embedded, and stored in the FAISS index.
#     Metadata (project name, client, sector, technologies) is stored in SQLite.

#     Accepted formats: PDF, DOCX, TXT

#     Form fields (all optional except file):
#       project_name  — e.g. "Land Records Portal"
#       client        — e.g. "Government of Telangana"
#       sector        — e.g. "government and public sector"
#       technologies  — comma-separated e.g. "Java, Spring Boot, Oracle"
#       force         — set to true to re-ingest an already-ingested file

#     This is the one-time setup step. Run once per document.
#     After this, POST /api/kb/match/{rfp_id} will find this document.
#     """
#     start_time = time.time()

#     # Write upload to a temp file (ingest_document needs a file path)
#     suffix  = os.path.splitext(file.filename)[1]
#     content = await file.read()

#     with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
#         tmp.write(content)
#         tmp_path = tmp.name

#     try:
#         result = await ingest_document(
#             file_path=tmp_path,
#             file_name=file.filename,
#             project_name=project_name,
#             client=client,
#             sector=sector,
#             technologies=technologies,
#             force=force,
#         )
#     finally:
#         os.unlink(tmp_path)

#     elapsed = round(time.time() - start_time, 2)

#     if result["status"] == "error":
#         raise HTTPException(422, result["reason"])

#     return JSONResponse({
#         **result,
#         "processing_time_seconds": elapsed,
#         "tip": (
#             "Document is now searchable. "
#             "Run POST /api/kb/match/{rfp_id} after analysing an RFP to find matches."
#         )
#     })


# # ── List documents ────────────────────────────────────────────────────────────

# @router.get("/kb/documents")
# def list_kb_documents():
#     """
#     List all documents currently in the knowledge base.

#     Returns metadata for each document: name, project, client, sector,
#     technologies, chunk count, and ingestion timestamp.
#     """
#     docs  = fetch_kb_documents()
#     stats = index_stats()

#     return JSONResponse({
#         "total_documents": len(docs),
#         "total_chunks":    stats.get("total_chunks", 0),
#         "documents":       docs,
#         "tip": (
#             "Add more documents via POST /api/kb/ingest. "
#             "The more past projects you add, the better the KB Matcher works."
#         ) if docs else (
#             "Knowledge base is empty. Upload past project documents to get started."
#         )
#     })


# # ── Delete document ───────────────────────────────────────────────────────────

# @router.delete("/kb/documents/{doc_id}")
# def remove_kb_document(doc_id: str):
#     """
#     Remove a document from the knowledge base.

#     Deletes both the FAISS vectors and the SQLite metadata row.
#     This rebuilds the FAISS index in-place — acceptable for small KBs.
#     """
#     # Remove from FAISS index
#     chunks_removed = remove_doc(doc_id)

#     # Remove from SQLite
#     db_removed = delete_kb_document(doc_id)

#     if not db_removed and chunks_removed == 0:
#         raise HTTPException(404, f"Document not found: {doc_id}")

#     return JSONResponse({
#         "success":        True,
#         "doc_id":         doc_id,
#         "chunks_removed": chunks_removed,
#     })


# # ── Match ─────────────────────────────────────────────────────────────────────

# @router.post("/kb/match/{rfp_id}")
# async def match_kb(rfp_id: str):
#     """
#     Find the most relevant past projects from the KB for a given RFP.

#     Flow:
#       1. Fetch RFP summary from DB
#       2. Embed the RFP's scope + tech requirements
#       3. Search FAISS for top similar chunks
#       4. Group by document, deduplicate
#       5. LLM call to rank and explain relevance
#       6. Return ranked matches

#     Prerequisites:
#       - RFP must have been analysed (POST /api/summarize)
#       - KB must have at least one document (POST /api/kb/ingest)

#     This runs after Gate 1 (bid decision = BID).
#     The matches returned here are used by the Proposal Generator
#     as evidence sections in Phase 3.
#     """
#     start_time = time.time()
#     callbacks  = get_callbacks()
#     llm        = get_llm(callbacks=callbacks)

#     # Fetch RFP summary
#     rfp_row = fetch_rfp(rfp_id)
#     if not rfp_row:
#         raise HTTPException(404, f"RFP not found: {rfp_id}")
#     if not rfp_row["summary_json"]:
#         raise HTTPException(
#             202,
#             f"RFP {rfp_id} is still being analysed. Try again in a moment."
#         )

#     summary = json.loads(rfp_row["summary_json"])

#     # Run the matcher
#     try:
#         result = await run_kb_matcher(summary, llm, callbacks)
#     except Exception as e:
#         raise HTTPException(500, f"KB Matcher failed: {str(e)}")

#     elapsed = round(time.time() - start_time, 2)

#     return JSONResponse({
#         "rfp_id":           rfp_id,
#         "matches":          result["matches"],
#         "total_searched":   result.get("total_searched", 0),
#         "kb_empty":         result.get("kb_empty", False),
#         "message":          result.get("message"),
#         "metadata": {
#             "model_used":              MODEL_NAME,
#             "processing_time_seconds": elapsed,
#             "llm_calls":               1,
#         }
#     })


# # ── Stats ─────────────────────────────────────────────────────────────────────

# @router.get("/kb/stats")
# def kb_stats():
#     """
#     Return KB index statistics.
#     Quick health check — how many chunks and documents are indexed.
#     """
#     stats = index_stats()
#     docs  = fetch_kb_documents()

#     return JSONResponse({
#         **stats,
#         "documents": [
#             {
#                 "file_name":    d["file_name"],
#                 "project_name": d["project_name"],
#                 "client":       d["client"],
#                 "sector":       d["sector"],
#                 "chunk_count":  d["chunk_count"],
#             }
#             for d in docs
#         ]
#     })


# # ── KB Chat ───────────────────────────────────────────────────────────────────

# @router.post("/kb/chat/{rfp_id}")
# async def kb_chat(rfp_id: str, body: KBChatRequest):
#     """
#     KB Refinement Chat — Gate 2 human-in-the-loop interface.

#     Human sends a natural language message to refine the KB matches.
#     Agent reads the current match list + conversation history + message
#     and returns an updated match list with a conversational reply.

#     Each call = 1 LLM call (~$0.001).

#     Request body:
#       message:         human's message e.g. "remove project 2"
#       current_matches: current list of match dicts from KB Matcher
#       history:         previous conversation turns

#     Returns:
#       updated_matches: modified match list
#       reply:           agent's response explaining what it did
#       search_query:    if agent needs KB re-search (frontend handles this)
#       action_taken:    what operation was performed
#     """
#     rfp_row = fetch_rfp(rfp_id)
#     if not rfp_row:
#         raise HTTPException(404, f"RFP not found: {rfp_id}")

#     callbacks = get_callbacks()
#     llm       = get_llm(callbacks=callbacks)

#     try:
#         result = await run_kb_chat(
#             current_matches=body.current_matches,
#             human_message=body.message,
#             history=body.history,
#             llm=llm,
#             callbacks=callbacks,
#         )
#     except Exception as e:
#         raise HTTPException(500, f"KB Chat Agent failed: {str(e)}")

#     return JSONResponse({
#         "rfp_id":          rfp_id,
#         "updated_matches": result.get("updated_matches", body.current_matches),
#         "reply":           result.get("reply", ""),
#         "search_query":    result.get("search_query"),
#         "action_taken":    result.get("action_taken", "UNKNOWN"),
#     })


# # ── KB Approval ───────────────────────────────────────────────────────────────

# @router.post("/kb/approve/{rfp_id}")
# async def approve_kb_references(rfp_id: str, body: KBApproveRequest):
#     """
#     Gate 2 — Human approves KB references.

#     Stores the approved reference list. After this:
#       - GET /api/kb/approve/{rfp_id} returns the approved list
#       - Pricing Estimator is unlocked (frontend checks this gate)

#     Request body:
#       approved_refs: list of approved match dicts
#                      (only those with included=true or explicitly approved)

#     Called when human clicks APPROVE REFERENCES in the UI.
#     """
#     rfp_row = fetch_rfp(rfp_id)
#     if not rfp_row:
#         raise HTTPException(404, f"RFP not found: {rfp_id}")

#     if not body.approved_refs:
#         raise HTTPException(400, "approved_refs cannot be empty.")

#     approval_id = store_kb_approval(rfp_id, body.approved_refs)

#     print(f"[KB GATE 2] rfp_id={rfp_id} | "
#           f"approved {len(body.approved_refs)} references | "
#           f"approval_id={approval_id}")

#     return JSONResponse({
#         "success":     True,
#         "rfp_id":      rfp_id,
#         "approval_id": approval_id,
#         "approved_count": len(body.approved_refs),
#         "message":     (
#             f"Gate 2 passed. {len(body.approved_refs)} reference(s) approved. "
#             "Pricing Estimator is now unlocked."
#         )
#     })


# # @router.get("/kb/approve/{rfp_id}")
# # def get_kb_approval(rfp_id: str):
# #     """
# #     Check if Gate 2 has been passed for an RFP.
# #     Returns the approved references if approved, 404 if not yet approved.
# #     Used by frontend to decide whether to unlock Pricing Estimator.
# #     """
# #     approval = fetch_kb_approval(rfp_id)
# #     if not approval:
# #         raise HTTPException(
# #             404,
# #             f"Gate 2 not yet passed for {rfp_id}. "
# #             "Approve KB references via POST /api/kb/approve/{rfp_id}."
# #         )
# #     return JSONResponse({
# #         "rfp_id":         rfp_id,
# #         "approval_id":    approval["approval_id"],
# #         "approved_refs":  approval["approved_refs"],
# #         "approved_count": len(approval["approved_refs"]),
# #         "approved_at":    approval["approved_at"],
# #     })

# @router.post("/kb/approve/{rfp_id}")
# async def approve_kb_refs(rfp_id: str, body: KBApproveRequest):
#     """
#     Gate 2 — Persist human-approved KB references.
#     Called by the frontend when user clicks 'Approve References'.
#     Without this call, fetch_kb_approval() returns None and
#     POST /api/price/approve returns 400 'Gate 2 not passed'.
#     """
#     rfp_row = fetch_rfp(rfp_id)
#     if not rfp_row:
#         raise HTTPException(404, f"RFP not found: {rfp_id}")
 
#     if not body.approved_refs:
#         raise HTTPException(400, "approved_refs must not be empty.")
 
#     approval_id = store_kb_approval(rfp_id, body.approved_refs)
 
#     return JSONResponse({
#         "success":     True,
#         "rfp_id":      rfp_id,
#         "approval_id": approval_id,
#         "ref_count":   len(body.approved_refs),
#         "message":     "Gate 2 passed. KB references approved.",
#     })


"""
routes/kb_routes.py
====================
Knowledge Base endpoints.

Endpoints:
  POST /api/kb/ingest          — upload and ingest a document into the KB
  GET  /api/kb/documents       — list all documents currently in the KB
  DELETE /api/kb/documents/{doc_id} — remove a document from the KB
  POST /api/kb/match/{rfp_id}  — find top matching past projects for an RFP
  GET  /api/kb/stats           — KB index stats (total chunks, total docs)
  POST /api/kb/chat/{rfp_id}   — Gate 2 refinement chat
  POST /api/kb/approve/{rfp_id} — Gate 2 approval (now accepts empty refs + skip_reason)

CHANGE: KBApproveRequest now accepts an optional skip_reason field.
  When approved_refs is empty AND skip_reason is provided, Gate 2 is
  considered passed with no references — the scorer runs normally but
  the proposal generator notes this is a new-domain engagement.
  This handles the case where KB returns 0 matches and the user chooses
  to proceed anyway rather than stopping the pipeline.
"""

import json
import os
import tempfile
import time
from typing import Optional, List

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from database.db import (
    fetch_rfp, fetch_kb_documents, delete_kb_document,
    store_kb_approval, fetch_kb_approval,
)
from functions.kb_matcher import run_kb_matcher
from agents.kb_chat_agent import run_kb_chat
from vector_store.ingest import ingest_document
from vector_store.kb_store import index_stats, remove_doc, search
from utils.llm import get_callbacks, get_llm
from config.settings import MODEL_NAME

router = APIRouter()


class KBChatRequest(BaseModel):
    message:         str
    current_matches: list
    history:         List[dict] = []


class KBApproveRequest(BaseModel):
    approved_refs: list
    skip_reason:   Optional[str] = None   # ← NEW: set when user skips KB with 0 matches


# ── Ingest ────────────────────────────────────────────────────────────────────

@router.post("/kb/ingest")
async def ingest_kb_document(
    file:         UploadFile = File(...),
    project_name: Optional[str] = Form(None),
    client:       Optional[str] = Form(None),
    sector:       Optional[str] = Form(None),
    technologies: Optional[str] = Form(None),
    force:        bool = Form(False),
):
    """
    Upload a document and ingest it into the knowledge base.
    Accepted formats: PDF, DOCX, TXT
    """
    start_time = time.time()

    suffix  = os.path.splitext(file.filename)[1]
    content = await file.read()

    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(content)
        tmp_path = tmp.name

    try:
        result = await ingest_document(
            file_path=tmp_path,
            file_name=file.filename,
            project_name=project_name,
            client=client,
            sector=sector,
            technologies=technologies,
            force=force,
        )
    finally:
        os.unlink(tmp_path)

    elapsed = round(time.time() - start_time, 2)

    if result["status"] == "error":
        raise HTTPException(422, result["reason"])

    return JSONResponse({
        **result,
        "processing_time_seconds": elapsed,
        "tip": (
            "Document is now searchable. "
            "Run POST /api/kb/match/{rfp_id} after analysing an RFP to find matches."
        )
    })


# ── List documents ────────────────────────────────────────────────────────────

@router.get("/kb/documents")
def list_kb_documents():
    """List all documents currently in the knowledge base."""
    docs  = fetch_kb_documents()
    stats = index_stats()

    return JSONResponse({
        "total_documents": len(docs),
        "total_chunks":    stats.get("total_chunks", 0),
        "documents":       docs,
        "tip": (
            "Add more documents via POST /api/kb/ingest."
        ) if docs else (
            "Knowledge base is empty. Upload past project documents to get started."
        )
    })


# ── Delete document ───────────────────────────────────────────────────────────

@router.delete("/kb/documents/{doc_id}")
def remove_kb_document(doc_id: str):
    """Remove a document from the knowledge base (FAISS + SQLite)."""
    chunks_removed = remove_doc(doc_id)
    db_removed     = delete_kb_document(doc_id)

    if not db_removed and chunks_removed == 0:
        raise HTTPException(404, f"Document not found: {doc_id}")

    return JSONResponse({
        "success":        True,
        "doc_id":         doc_id,
        "chunks_removed": chunks_removed,
    })


# ── Match ─────────────────────────────────────────────────────────────────────

@router.post("/kb/match/{rfp_id}")
async def match_kb(rfp_id: str):
    """
    Find the most relevant past projects from the KB for a given RFP.

    Returns matches (possibly empty list) — the frontend is responsible for
    presenting the user with a proceed/stop decision when matches is empty.
    This endpoint never hard-stops the pipeline on its own.
    """
    start_time = time.time()
    callbacks  = get_callbacks()
    llm        = get_llm(callbacks=callbacks)

    rfp_row = fetch_rfp(rfp_id)
    if not rfp_row:
        raise HTTPException(404, f"RFP not found: {rfp_id}")
    if not rfp_row["summary_json"]:
        raise HTTPException(
            202,
            f"RFP {rfp_id} is still being analysed. Try again in a moment."
        )

    summary = json.loads(rfp_row["summary_json"])

    try:
        result = await run_kb_matcher(summary, llm, callbacks)
    except Exception as e:
        raise HTTPException(500, f"KB Matcher failed: {str(e)}")

    elapsed = round(time.time() - start_time, 2)

    return JSONResponse({
        "rfp_id":         rfp_id,
        "matches":        result["matches"],
        "match_count":    result["match_count"],
        "total_searched": result.get("total_searched", 0),
        "kb_empty":       result.get("kb_empty", False),
        "message":        result.get("message"),
        "metadata": {
            "model_used":              MODEL_NAME,
            "processing_time_seconds": elapsed,
            "llm_calls":               0 if result.get("kb_empty") else 1,
        }
    })


# ── Stats ─────────────────────────────────────────────────────────────────────

@router.get("/kb/stats")
def kb_stats():
    """Return KB index statistics."""
    stats = index_stats()
    docs  = fetch_kb_documents()

    return JSONResponse({
        **stats,
        "documents": [
            {
                "file_name":    d["file_name"],
                "project_name": d["project_name"],
                "client":       d["client"],
                "sector":       d["sector"],
                "chunk_count":  d["chunk_count"],
            }
            for d in docs
        ]
    })


# ── KB Chat ───────────────────────────────────────────────────────────────────

@router.post("/kb/chat/{rfp_id}")
async def kb_chat(rfp_id: str, body: KBChatRequest):
    """
    KB Refinement Chat — Gate 2 human-in-the-loop interface.
    Only relevant when matches were found. Each call = 1 LLM call.
    """
    rfp_row = fetch_rfp(rfp_id)
    if not rfp_row:
        raise HTTPException(404, f"RFP not found: {rfp_id}")

    callbacks = get_callbacks()
    llm       = get_llm(callbacks=callbacks)

    try:
        result = await run_kb_chat(
            current_matches=body.current_matches,
            human_message=body.message,
            history=body.history,
            llm=llm,
            callbacks=callbacks,
        )
    except Exception as e:
        raise HTTPException(500, f"KB Chat Agent failed: {str(e)}")

    return JSONResponse({
        "rfp_id":          rfp_id,
        "updated_matches": result.get("updated_matches", body.current_matches),
        "reply":           result.get("reply", ""),
        "search_query":    result.get("search_query"),
        "action_taken":    result.get("action_taken", "UNKNOWN"),
    })


# ── KB Approval (Gate 2) ──────────────────────────────────────────────────────

@router.post("/kb/approve/{rfp_id}")
async def approve_kb_refs(rfp_id: str, body: KBApproveRequest):
    """
    Gate 2 — Persist human-approved KB references.

    Two valid call patterns:

    1. Normal path (matches found, user approved some):
       { "approved_refs": [ ...match dicts... ] }

    2. Skip path (no matches found, user chose to proceed anyway):
       { "approved_refs": [], "skip_reason": "No KB matches found — new domain." }

    In both cases Gate 2 is marked as passed. The scorer runs either way.
    The skip_reason is stored so the proposal generator can note in the
    proposal that this is a new domain engagement with no prior references.

    Returns 400 if approved_refs is empty AND no skip_reason is provided,
    since that likely means a frontend bug (approve clicked with nothing selected).
    """
    rfp_row = fetch_rfp(rfp_id)
    if not rfp_row:
        raise HTTPException(404, f"RFP not found: {rfp_id}")

    # Guard: empty refs with no skip_reason = accidental approval
    if not body.approved_refs and not body.skip_reason:
        raise HTTPException(
            400,
            "approved_refs is empty and no skip_reason was provided. "
            "Select at least one reference, or pass a skip_reason to proceed without references."
        )

    # Build the payload to store
    approval_payload = body.approved_refs
    skipped          = len(body.approved_refs) == 0

    if skipped:
        # Store a sentinel so downstream agents know this was a skip
        approval_payload = [{
            "__kb_skipped__": True,
            "skip_reason":    body.skip_reason,
        }]

    approval_id = store_kb_approval(rfp_id, approval_payload)

    ref_count   = 0 if skipped else len(body.approved_refs)
    message     = (
        f"Gate 2 passed (no references — new domain). Scorer is now unlocked."
        if skipped else
        f"Gate 2 passed. {ref_count} reference(s) approved. Scorer is now unlocked."
    )

    print(f"[KB GATE 2] rfp_id={rfp_id} | "
          f"skipped={skipped} | refs={ref_count} | approval_id={approval_id}")

    return JSONResponse({
        "success":     True,
        "rfp_id":      rfp_id,
        "approval_id": approval_id,
        "ref_count":   ref_count,
        "skipped":     skipped,
        "message":     message,
    })