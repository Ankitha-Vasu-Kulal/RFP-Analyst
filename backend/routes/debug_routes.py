"""
routes/debug_routes.py
=======================
Health check and debug endpoints.

Split into two routers:
  health_router — GET /api/health, always mounted, no auth (liveness probes
                  need to work before any secret is configured/injected).
  router        — GET /api/debug/db, GET /api/debug/db/{rfp_id}. Only
                  mounted when ENV != "production" (see main.py), and still
                  requires the same X-API-Key auth as every other /api route.
"""

import json
import os

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from database.db import get_db, fetch_rfp
from config.settings import DB_PATH

health_router = APIRouter()
router = APIRouter()


@health_router.get("/health")
def health():
    """
    Check server health, DB connectivity, and running stats.
    Open http://localhost:8000/api/health to verify the server is running.
    """
    try:
        with get_db() as conn:
            rfp_count   = conn.execute("SELECT COUNT(*) FROM rfp_documents").fetchone()[0]
            score_count = conn.execute("SELECT COUNT(*) FROM bid_scores").fetchone()[0]
            bid_count   = conn.execute(
                "SELECT COUNT(*) FROM bid_scores WHERE recommendation='BID'"
            ).fetchone()[0]
            nobid_count = conn.execute(
                "SELECT COUNT(*) FROM bid_scores WHERE recommendation='NO_BID'"
            ).fetchone()[0]
        db_status = "ok"
    except Exception as e:
        rfp_count = score_count = bid_count = nobid_count = 0
        db_status = f"error: {e}"

    return {
        "status":  "ok",
        "version": "3.0.0",
        "components_built": [
            "RFP Analyser (3-call pipeline)",
            "Win/No-Bid Scorer (1-call function)",
        ],
        "components_pending": [
            "KB Matcher",
            "Clarification Q Generator",
            "Pricing Estimator",
            "Proposal Generator",
            "Compliance Checker",
            "Deadline Tracker",
            "Feedback Logger",
        ],
        "llm_calls": {
            "per_summarize": 3,
            "per_score":     1,
        },
        "database": {
            "status":       db_status,
            "path":         os.path.abspath(DB_PATH),
            "rfps_stored":  rfp_count,
            "scores_stored": score_count,
            "bid_decisions": {
                "BID":    bid_count,
                "NO_BID": nobid_count,
                "REVIEW": score_count - bid_count - nobid_count,
            }
        }
    }


@router.get("/debug/db")
def debug_db():
    """
    List last 5 RFPs in the DB.
    Open http://localhost:8000/api/debug/db to verify data is being stored.

    Returns:
      - DB file path and whether it exists at that path
      - Total RFP count
      - Last 5 records with status (pending/complete) and timestamps
      - Step-by-step instructions for verifying in a SQLite viewer
    """
    db_path     = os.path.abspath(DB_PATH)
    file_exists = os.path.isfile(db_path)

    try:
        with get_db() as conn:
            total = conn.execute(
                "SELECT COUNT(*) FROM rfp_documents"
            ).fetchone()[0]

            rows = conn.execute(
                """
                SELECT
                    rfp_id,
                    source_name,
                    LENGTH(raw_text)     AS raw_text_chars,
                    LENGTH(summary_json) AS summary_json_chars,
                    CASE WHEN summary_json IS NULL
                         THEN 'pending' ELSE 'complete'
                    END AS status,
                    datetime(created_at,   'unixepoch', 'localtime') AS created_at,
                    datetime(processed_at, 'unixepoch', 'localtime') AS processed_at
                FROM rfp_documents
                ORDER BY created_at DESC
                LIMIT 5
                """
            ).fetchall()

        records  = [dict(row) for row in rows]
        db_error = None

    except Exception as e:
        total    = 0
        records  = []
        db_error = str(e)

    return JSONResponse({
        "database": {
            "path":         db_path,
            "file_exists":  file_exists,
            "file_size_kb": round(os.path.getsize(db_path) / 1024, 2) if file_exists else 0,
            "total_rfps":   total,
            "error":        db_error,
        },
        "last_5_rfps": records,
        "how_to_verify": {
            "step_1": "Check file_exists is true",
            "step_2": f"Point your SQLite viewer to: {db_path}",
            "step_3": "Run: SELECT rfp_id, source_name, status FROM rfp_documents",
            "step_4": "total_rfps should go up by 1 after each summarize call",
        }
    })


@router.get("/debug/db/{rfp_id}")
def debug_single_rfp(rfp_id: str):
    """
    Inspect a single RFP record.
    Shows first 500 chars of raw_text and full summary for verification.
    """
    row = fetch_rfp(rfp_id)
    if not row:
        raise HTTPException(404, f"No record found for rfp_id: {rfp_id}")

    raw_text     = row["raw_text"] or ""
    summary_json = row["summary_json"]

    return JSONResponse({
        "rfp_id":      row["rfp_id"],
        "source_name": row["source_name"],
        "created_at":  row["created_at"],
        "processed_at":row["processed_at"],
        "raw_text": {
            "stored":          len(raw_text) > 0,
            "total_chars":     len(raw_text),
            "first_500_chars": raw_text[:500] + ("..." if len(raw_text) > 500 else ""),
        },
        "summary": {
            "stored":  summary_json is not None,
            "content": json.loads(summary_json) if summary_json else None,
        }
    })
