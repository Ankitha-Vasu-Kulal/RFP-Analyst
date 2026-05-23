# """
# routes/decision_routes.py
# ==========================
# Gate 1 — Human bid/no-bid decision endpoints.

# The human reviews the Win/No-Bid score card in the UI and clicks
# BID or NO BID. That click calls POST /api/decision/{rfp_id}.
# The decision is stored in gate_decisions and returned on GET.

# Endpoints:
#   POST /api/decision/{rfp_id}  — record Gate 1 decision
#   GET  /api/decision/{rfp_id}  — fetch current Gate 1 decision
# """

# import time
# from fastapi import APIRouter, HTTPException, Request
# from fastapi.responses import JSONResponse

# from database.db import (
#     fetch_rfp, fetch_bid_score,
#     store_gate_decision, fetch_gate_decision
# )

# router = APIRouter()


# @router.post("/decision/{rfp_id}")
# async def record_decision(rfp_id: str, request: Request):
#     """
#     Record the human's Gate 1 bid/no-bid decision.

#     Request body (JSON):
#       {
#         "decision": "BID" | "NO_BID",    ← required
#         "reason":   "optional note"       ← optional
#       }

#     The rfp_id must exist and must already have a score.
#     Returns the stored decision with timestamp.
#     """
#     body = await request.json()
#     decision = body.get("decision", "").upper().strip()
#     reason   = body.get("reason", "").strip() or None

#     # Validate decision value
#     if decision not in ("BID", "NO_BID"):
#         raise HTTPException(
#             400,
#             "decision must be 'BID' or 'NO_BID'"
#         )

#     # RFP must exist
#     rfp_row = fetch_rfp(rfp_id)
#     if not rfp_row:
#         raise HTTPException(404, f"RFP not found: {rfp_id}")

#     # Should have a score before a decision is recorded
#     score_row = fetch_bid_score(rfp_id)
#     if not score_row:
#         raise HTTPException(
#             400,
#             f"No score found for {rfp_id}. "
#             f"Run POST /api/score/{rfp_id} before recording a decision."
#         )

#     decision_id = store_gate_decision(
#         rfp_id=rfp_id,
#         gate=1,
#         decision=decision,
#         reason=reason
#     )

#     print(
#         f"[GATE 1] rfp_id={rfp_id} | "
#         f"decision={decision} | "
#         f"reason={reason or 'none'}"
#     )

#     return JSONResponse({
#         "success":     True,
#         "decision_id": decision_id,
#         "rfp_id":      rfp_id,
#         "gate":        1,
#         "decision":    decision,
#         "reason":      reason,
#         "decided_at":  time.time(),
#         "message": (
#             "Decision recorded. RFP archived — no further action."
#             if decision == "NO_BID"
#             else
#             "Decision recorded. KB Matcher will run next (Phase 2)."
#         )
#     })


# @router.get("/decision/{rfp_id}")
# def get_decision(rfp_id: str):
#     """
#     Fetch the current Gate 1 decision for an RFP.
#     Returns 404 if no decision has been recorded yet.

#     Used by the frontend to restore UI state when the page is refreshed
#     — if a decision exists, show it as already made rather than showing
#     the BID / NO BID buttons again.
#     """
#     row = fetch_gate_decision(rfp_id, gate=1)
#     if not row:
#         raise HTTPException(
#             404,
#             f"No Gate 1 decision recorded for {rfp_id} yet."
#         )

#     return JSONResponse({
#         "decision_id": row["decision_id"],
#         "rfp_id":      row["rfp_id"],
#         "gate":        row["gate"],
#         "decision":    row["decision"],
#         "reason":      row["reason"],
#         "decided_at":  row["decided_at"],
#     })

"""
routes/decision_routes.py
==========================
Gate 1 — Human bid/no-bid decision endpoints.

The human reviews the Win/No-Bid score card in the UI and clicks
BID or NO BID. That click calls POST /api/decision/{rfp_id}.
The decision is stored in gate_decisions and returned on GET.

Endpoints:
  POST /api/decision/{rfp_id}  — record Gate 1 decision
  GET  /api/decision/{rfp_id}  — fetch current Gate 1 decision
"""

import time
from typing import Optional
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from database.db import (
    fetch_rfp, fetch_bid_score,
    store_gate_decision, fetch_gate_decision
)

router = APIRouter()


class DecisionRequest(BaseModel):
    decision:         str             # "BID" or "NO_BID"
    reason:           Optional[str] = None
    skip_score_check: bool = False    # set True when decision is made before scoring

# @router.post("/decision/{rfp_id}")
# async def record_decision(rfp_id: str, request: Request):
#     """
#     Record the human's Gate 1 bid/no-bid decision.

#     Request body (JSON):
#       {
#         "decision": "BID" | "NO_BID",    ← required
#         "reason":   "optional note"       ← optional
#       }

#     The rfp_id must exist and must already have a score.
#     Returns the stored decision with timestamp.
#     """
#     body = await request.json()
#     decision = (body.get("decision") or "").upper().strip()
#     # reason can be null from JS — guard against None.strip() crash
#     raw_reason = body.get("reason")
#     reason = raw_reason.strip() if isinstance(raw_reason, str) else None
#     reason = reason or None   # convert empty string to None

#     # Validate decision value
#     if decision not in ("BID", "NO_BID"):
#         raise HTTPException(400, f"decision must be 'BID' or 'NO_BID', got: '{decision}'"
#         )

#     # RFP must exist
#     rfp_row = fetch_rfp(rfp_id)
#     if not rfp_row:
#         raise HTTPException(404, f"RFP not found: {rfp_id}")

#     # Should have a score before a decision is recorded
#     score_row = fetch_bid_score(rfp_id)
#     if not score_row:
#         raise HTTPException(
#             400,
#             f"No score found for {rfp_id}. "
#             f"Run POST /api/score/{rfp_id} before recording a decision."
#         )

#     decision_id = store_gate_decision(
#         rfp_id=rfp_id,
#         gate=1,
#         decision=decision,
#         reason=reason
#     )

#     print(
#         f"[GATE 1] rfp_id={rfp_id} | "
#         f"decision={decision} | "
#         f"reason={reason or 'none'}"
#     )

#     return JSONResponse({
#         "success":     True,
#         "decision_id": decision_id,
#         "rfp_id":      rfp_id,
#         "gate":        1,
#         "decision":    decision,
#         "reason":      reason,
#         "decided_at":  time.time(),
#         "message": (
#             "Decision recorded. RFP archived — no further action."
#             if decision == "NO_BID"
#             else
#             "Decision recorded. KB Matcher will run next (Phase 2)."
#         )
#     })


# @router.get("/decision/{rfp_id}")
# def get_decision(rfp_id: str):
#     """
#     Fetch the current Gate 1 decision for an RFP.
#     Returns 404 if no decision has been recorded yet.

#     Used by the frontend to restore UI state when the page is refreshed
#     — if a decision exists, show it as already made rather than showing
#     the BID / NO BID buttons again.
#     """
#     row = fetch_gate_decision(rfp_id, gate=1)
#     if not row:
#         raise HTTPException(
#             404,
#             f"No Gate 1 decision recorded for {rfp_id} yet."
#         )

#     return JSONResponse({
#         "decision_id": row["decision_id"],
#         "rfp_id":      row["rfp_id"],
#         "gate":        row["gate"],
#         "decision":    row["decision"],
#         "reason":      row["reason"],
#         "decided_at":  row["decided_at"],
#     })


@router.post("/decision/{rfp_id}")
async def record_decision(rfp_id: str, body: DecisionRequest):
    """
    Record the human Gate 1 bid/no-bid decision for an RFP.
 
    Decision rules:
      - BID always requires a prior score (the team must have seen the analysis).
      - NO_BID can be recorded at any point — including before scoring — because
        a company should always be able to close out an RFP without being forced
        through the full pipeline first.
 
    Request body:
      decision:         "BID" or "NO_BID"
      reason:           optional free-text note
      skip_score_check: if True, the score existence check is skipped.
                        The frontend sets this when the user stops from the
                        KB no-match panel before scoring has run.
    """
    decision = body.decision.upper().strip()
    if decision not in ("BID", "NO_BID"):
        raise HTTPException(400, "decision must be 'BID' or 'NO_BID'.")
 
    # Verify the RFP exists
    rfp_row = fetch_rfp(rfp_id)
    if not rfp_row:
        raise HTTPException(404, f"RFP not found: {rfp_id}")
 
    # Score check — required for BID, optional for NO_BID
    score_row = fetch_bid_score(rfp_id)
 
    if not score_row:
        if decision == "BID":
            # BID without a score is a genuine blocker — the team hasn't
            # reviewed the analysis yet.
            raise HTTPException(
                400,
                "The bid score hasn't been calculated yet. "
                "Please wait for the scoring panel to load — it runs automatically "
                "after KB references are approved. If it hasn't appeared, try "
                "refreshing the page."
            )
        elif decision == "NO_BID" and not body.skip_score_check:
            # NO_BID without a score and without an explicit skip signal.
            # Still allow it — closing an RFP should never be blocked.
            # Log a warning but proceed.
            print(
                f"[DECISION] NO_BID recorded for {rfp_id} before scoring completed. "
                f"skip_score_check={body.skip_score_check}"
            )
 
    # Record the decision
    decision_id = store_gate_decision(
        rfp_id=rfp_id,
        gate=1,
        decision=decision,
        reason=body.reason,
    )
 
    print(
        f"[DECISION] rfp_id={rfp_id} | decision={decision} | "
        f"decision_id={decision_id} | skip_score_check={body.skip_score_check}"
    )
 
    return JSONResponse({
        "success":     True,
        "rfp_id":      rfp_id,
        "decision":    decision,
        "decision_id": decision_id,
        "reason":      body.reason,
        "message": (
            "Bid decision recorded. Pricing estimator is now unlocked."
            if decision == "BID" else
            "No-bid decision recorded. This RFP has been closed."
        ),
    })
 
 
@router.get("/decision/{rfp_id}")
async def get_decision(rfp_id: str):
    """
    Retrieve the most recent Gate 1 decision for an RFP.
    Returns 404 if no decision has been recorded yet.
    """
    rfp_row = fetch_rfp(rfp_id)
    if not rfp_row:
        raise HTTPException(404, f"RFP not found: {rfp_id}")
 
    decision_row = fetch_gate_decision(rfp_id, gate=1)
    if not decision_row:
        raise HTTPException(
            404,
            f"No decision recorded yet for this RFP. "
            f"Complete the bid scoring step and use the BID / NO BID buttons to record your decision."
        )
 
    return JSONResponse({
        "rfp_id":      rfp_id,
        "decision":    decision_row["decision"],
        "reason":      decision_row["reason"],
        "decided_at":  decision_row["decided_at"],
        "decision_id": decision_row["decision_id"],
    })