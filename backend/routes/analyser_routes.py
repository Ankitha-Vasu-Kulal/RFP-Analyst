# """
# routes/analyser_routes.py
# ==========================
# Endpoints for the RFP Analyser agent.

# Endpoints:
#   POST /api/summarize        — upload PDF or paste text, get structured summary
#   GET  /api/rfp/{rfp_id}     — fetch stored RFP record (metadata + summary)
#   GET  /api/rfp/{rfp_id}/raw — fetch raw extracted text (for downstream agents)
#   GET  /api/rfp/{rfp_id}/summary — fetch summary JSON only
# """

# import json
# import time
# import uuid
# from typing import Optional

# from fastapi import APIRouter, File, Form, HTTPException, UploadFile
# from fastapi.responses import JSONResponse

# from agents.rfp_analyser import extract_text_from_file, run_analyser
# from database.db import fetch_rfp, store_raw_text, store_summary
# from utils.llm import get_callbacks, get_llm
# from utils.tokens import calculate_cost, cost_breakdown
# from config.settings import MODEL_NAME, PRICING

# router = APIRouter()


# @router.post("/summarize")
# async def summarize_rfp(
#     file: Optional[UploadFile] = File(None),
#     text_content: Optional[str] = Form(None),
# ):
#     """
#     RFP Analyser — 3-call map-reduce pipeline.

#     Accepts either:
#       - A PDF or TXT file upload (multipart/form-data)
#       - Plain text pasted into the text_content field

#     Pipeline:
#       1. Extract raw text
#       2. Store raw text in DB with unique rfp_id  ← crash-safe
#       3. Split into 2 halves
#       4. LLM calls 1 & 2 in parallel — map each half
#       5. LLM call 3 — reduce into structured JSON
#       6. Store summary in DB
#       7. Return summary + rfp_id

#     The rfp_id returned here is the key used by all downstream
#     components — scorer, KB matcher, proposal generator, etc.
#     """
#     start_time = time.time()
#     callbacks  = get_callbacks()
#     llm        = get_llm(callbacks=callbacks)

#     # ── Step 1: Extract raw text ─────────────────────────────────────────────
#     if file and file.filename:
#         rfp_text    = await extract_text_from_file(file)
#         source_name = file.filename
#     elif text_content:
#         rfp_text    = text_content
#         source_name = "pasted_text"
#     else:
#         raise HTTPException(400, "Provide either a file upload or text_content")

#     if len(rfp_text.strip()) < 50:
#         raise HTTPException(400, "Document is too short to analyse")

#     # ── Step 2: Store raw text immediately (before any LLM calls) ────────────
#     rfp_id = str(uuid.uuid4())
#     store_raw_text(rfp_id, source_name, rfp_text)
#     print(f"[ANALYSER] Stored raw text — rfp_id={rfp_id}, chars={len(rfp_text)}")

#     # ── Step 3: Run the 3-call analyser pipeline ──────────────────────────────
#     try:
#         summary_data, total_input, total_output = await run_analyser(
#             rfp_text, llm, callbacks
#         )
#     except Exception as e:
#         raise HTTPException(500, f"Analyser pipeline failed: {str(e)}")

#     # ── Step 4: Store summary ─────────────────────────────────────────────────
#     store_summary(rfp_id, summary_data)
#     print(f"[ANALYSER] Stored summary — rfp_id={rfp_id}")

#     elapsed = round(time.time() - start_time, 2)

#     return JSONResponse({
#         "success": True,
#         "rfp_id":  rfp_id,
#         "summary": summary_data,
#         "metadata": {
#             "source":                  source_name,
#             "model_used":              MODEL_NAME,
#             "processing_time_seconds": elapsed,
#             "llm_calls":               3,
#             "document_chunks":         2,
#             "cost":                    cost_breakdown(total_input, total_output),
#         }
#     })


# @router.get("/rfp/{rfp_id}")
# def get_rfp_record(rfp_id: str):
#     """
#     Fetch stored RFP metadata and summary.
#     Does not return raw_text — use /rfp/{rfp_id}/raw for that.
#     """
#     row = fetch_rfp(rfp_id)
#     if not row:
#         raise HTTPException(404, f"RFP not found: {rfp_id}")

#     return JSONResponse({
#         "rfp_id":          row["rfp_id"],
#         "source_name":     row["source_name"],
#         "created_at":      row["created_at"],
#         "processed_at":    row["processed_at"],
#         "raw_text_length": len(row["raw_text"]) if row["raw_text"] else 0,
#         "summary":         json.loads(row["summary_json"]) if row["summary_json"] else None,
#     })


# @router.get("/rfp/{rfp_id}/raw")
# def get_rfp_raw(rfp_id: str):
#     """
#     Fetch raw extracted text for an RFP.

#     Used by downstream agents that need original document wording:
#       Compliance Checker      — verifies exact requirement wording
#       Clarification Generator — quotes exact clause wording
#       Pricing Estimator       — reads full scope section verbatim
#       KB Matcher              — embeds full text for similarity search
#     """
#     row = fetch_rfp(rfp_id)
#     if not row:
#         raise HTTPException(404, f"RFP not found: {rfp_id}")

#     return JSONResponse({
#         "rfp_id":   row["rfp_id"],
#         "raw_text": row["raw_text"],
#         "chars":    len(row["raw_text"]),
#     })


# @router.get("/rfp/{rfp_id}/summary")
# def get_rfp_summary(rfp_id: str):
#     """
#     Fetch structured summary JSON only.

#     Used by agents that only need structured data:
#       Win/No-Bid Scorer  — reads requirements, budget, red flags
#       Proposal Generator — drafts from structured summary
#       Deadline Tracker   — reads key_dates
#     """
#     row = fetch_rfp(rfp_id)
#     if not row:
#         raise HTTPException(404, f"RFP not found: {rfp_id}")
#     if not row["summary_json"]:
#         raise HTTPException(202, f"RFP {rfp_id} summary is still processing")

#     return JSONResponse({
#         "rfp_id":  row["rfp_id"],
#         "summary": json.loads(row["summary_json"]),
#     })


"""
routes/analyser_routes.py
==========================
Endpoints for the RFP Analyser agent.

Endpoints:
  POST /api/summarize        — upload PDF or paste text, get structured summary
  GET  /api/rfp/{rfp_id}     — fetch stored RFP record (metadata + summary)
  GET  /api/rfp/{rfp_id}/raw — fetch raw extracted text (for downstream agents)
  GET  /api/rfp/{rfp_id}/summary — fetch summary JSON only
"""

import hashlib
import json
import time
import uuid
from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse

from agents.rfp_analyser import extract_text_from_file, run_analyser
from database.db import fetch_rfp, fetch_rfp_by_hash, store_raw_text, store_summary, store_scorer_input
from utils.llm import get_callbacks, get_llm
from utils.tokens import calculate_cost, cost_breakdown
from config.settings import MODEL_NAME, PRICING

router = APIRouter()


@router.post("/summarize")
async def summarize_rfp(
    file: Optional[UploadFile] = File(None),
    text_content: Optional[str] = Form(None),
):
    """
    RFP Analyser — 3-call map-reduce pipeline.

    Accepts either:
      - A PDF or TXT file upload (multipart/form-data)
      - Plain text pasted into the text_content field

    Pipeline:
      1. Extract raw text
      2. Store raw text in DB with unique rfp_id  ← crash-safe
      3. Split into 2 halves
      4. LLM calls 1 & 2 in parallel — map each half
      5. LLM call 3 — reduce into structured JSON
      6. Store summary in DB
      7. Return summary + rfp_id

    The rfp_id returned here is the key used by all downstream
    components — scorer, KB matcher, proposal generator, etc.
    """
    start_time = time.time()
    callbacks  = get_callbacks()
    llm        = get_llm(callbacks=callbacks)

    # ── Step 1: Extract raw text ─────────────────────────────────────────────
    if file and file.filename:
        rfp_text    = await extract_text_from_file(file)
        source_name = file.filename
    elif text_content:
        rfp_text    = text_content
        source_name = "pasted_text"
    else:
        raise HTTPException(400, "Provide either a file upload or text_content")

    if len(rfp_text.strip()) < 50:
        raise HTTPException(400, "Document is too short to analyse")

    # ── Step 2: Content hash deduplication ──────────────────────────────────
    # Hash the raw text — if we've seen this exact document before,
    # return the existing rfp_id + cached summary instead of re-running
    # the 3-call pipeline. This ensures the same document always produces
    # the same rfp_id, same summary, and same score.
    content_hash = hashlib.sha256(rfp_text.encode("utf-8")).hexdigest()
    existing_rfp  = fetch_rfp_by_hash(content_hash)

    if existing_rfp and existing_rfp["summary_json"]:
        print(f"[ANALYSER] Duplicate detected — returning cached rfp_id={existing_rfp['rfp_id']}")
        elapsed = round(time.time() - start_time, 2)
        return JSONResponse({
            "success": True,
            "rfp_id":  existing_rfp["rfp_id"],
            "summary": json.loads(existing_rfp["summary_json"]),
            "metadata": {
                "source":                  source_name,
                "model_used":              MODEL_NAME,
                "processing_time_seconds": elapsed,
                "llm_calls":               0,
                "document_chunks":         0,
                "cached":                  True,
                "cost":                    cost_breakdown(0, 0),
            }
        })

    # ── Step 3: Store raw text immediately (before any LLM calls) ────────────
    rfp_id = str(uuid.uuid4())
    store_raw_text(rfp_id, source_name, rfp_text, content_hash)
    print(f"[ANALYSER] Stored raw text — rfp_id={rfp_id}, chars={len(rfp_text)}")

    # ── Step 4: Run the 3-call analyser pipeline ──────────────────────────────
    try:
        summary_data, scorer_input_data, total_input, total_output = await run_analyser(
            rfp_text, llm, callbacks
        )
    except Exception as e:
        raise HTTPException(500, f"Analyser pipeline failed: {str(e)}")

    # ── Step 5: Store both JSONs ──────────────────────────────────────────────
    store_summary(rfp_id, summary_data)
    if scorer_input_data:
        store_scorer_input(rfp_id, scorer_input_data)
    print(f"[ANALYSER] Stored summary + scorer_input — rfp_id={rfp_id}")

    elapsed = round(time.time() - start_time, 2)

    return JSONResponse({
        "success": True,
        "rfp_id":  rfp_id,
        "summary": summary_data,
        "metadata": {
            "source":                  source_name,
            "model_used":              MODEL_NAME,
            "processing_time_seconds": elapsed,
            "llm_calls":               3,
            "document_chunks":         2,
            "cost":                    cost_breakdown(total_input, total_output),
        }
    })


@router.get("/rfp/{rfp_id}")
def get_rfp_record(rfp_id: str):
    """
    Fetch stored RFP metadata and summary.
    Does not return raw_text — use /rfp/{rfp_id}/raw for that.
    """
    row = fetch_rfp(rfp_id)
    if not row:
        raise HTTPException(404, f"RFP not found: {rfp_id}")

    return JSONResponse({
        "rfp_id":          row["rfp_id"],
        "source_name":     row["source_name"],
        "created_at":      row["created_at"],
        "processed_at":    row["processed_at"],
        "raw_text_length": len(row["raw_text"]) if row["raw_text"] else 0,
        "summary":         json.loads(row["summary_json"]) if row["summary_json"] else None,
    })


@router.get("/rfp/{rfp_id}/raw")
def get_rfp_raw(rfp_id: str):
    """
    Fetch raw extracted text for an RFP.

    Used by downstream agents that need original document wording:
      Compliance Checker      — verifies exact requirement wording
      Clarification Generator — quotes exact clause wording
      Pricing Estimator       — reads full scope section verbatim
      KB Matcher              — embeds full text for similarity search
    """
    row = fetch_rfp(rfp_id)
    if not row:
        raise HTTPException(404, f"RFP not found: {rfp_id}")

    return JSONResponse({
        "rfp_id":   row["rfp_id"],
        "raw_text": row["raw_text"],
        "chars":    len(row["raw_text"]),
    })


@router.get("/rfp/{rfp_id}/summary")
def get_rfp_summary(rfp_id: str):
    """
    Fetch structured summary JSON only.

    Used by agents that only need structured data:
      Win/No-Bid Scorer  — reads requirements, budget, red flags
      Proposal Generator — drafts from structured summary
      Deadline Tracker   — reads key_dates
    """
    row = fetch_rfp(rfp_id)
    if not row:
        raise HTTPException(404, f"RFP not found: {rfp_id}")
    if not row["summary_json"]:
        raise HTTPException(202, f"RFP {rfp_id} summary is still processing")

    return JSONResponse({
        "rfp_id":  row["rfp_id"],
        "summary": json.loads(row["summary_json"]),
    })