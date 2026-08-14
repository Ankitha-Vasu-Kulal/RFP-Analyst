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
