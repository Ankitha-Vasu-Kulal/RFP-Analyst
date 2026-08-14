"""
routes/pricing_routes.py
=========================
Pricing Estimator endpoints.

Endpoints:
  POST /api/price/{rfp_id}          — run pricing estimator (2 LLM calls)
  GET  /api/price/{rfp_id}          — fetch stored pricing estimate
  POST /api/price/approve/{rfp_id}  — Gate 3: human approves pricing
  GET  /api/price/approve/{rfp_id}  — check Gate 3 status
"""

import json
import time
import logging

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from agents.pricing_estimator import run_pricing_estimator, NO_PRICING_DATA
from database.db import (
    fetch_rfp, fetch_scorer_input,
    get_company_profile,
    store_pricing_estimate, fetch_pricing_estimate,
    store_pricing_approval, fetch_pricing_approval,
    fetch_gate_decision, fetch_kb_approval,
)
from utils.llm import get_callbacks, get_llm
from utils.tokens import cost_breakdown
from config.settings import MODEL_NAME

logger = logging.getLogger(__name__)
router = APIRouter()


class PricingApproveRequest(BaseModel):
    approved_pricing: dict
    notes: str = ""


# ── POST /api/price/{rfp_id} ─────────────────────────────────────────────────

@router.post("/price/{rfp_id}")
async def estimate_pricing(rfp_id: str):
    """
    Run the Pricing Estimator agent for an analysed RFP.

    Prerequisites:
      - RFP analysed (POST /api/summarize)
      - Gate 1 decision = BID (POST /api/decision/{rfp_id})

    Flow:
      1. Verify RFP + BID decision
      2. Fetch scorer_json (contains resource_requirements, commercial_terms,
         strategic_notes — all verbatim from the analyser's Call 3)
      3. Fetch company profile (rate_card + pricing_config)
      4. Run 2-call pricing agent:
         • Call 1 DECOMPOSE: reads scorer_input.resource_requirements as
           primary source — one work_breakdown entry per role string
         • Call 2 PRICE: applies rate card, produces commercial table
      5. Store and return

    Response — normal:
      { success, rfp_id, estimate_id, pricing: { line_items, summary, ... }, metadata }

    Response — no staffing data (goods/SaaS RFPs):
      { success, rfp_id, no_pricing_data: true, reason, metadata }
      HTTP 200 — UI shows a contextual message, not a zeroed pricing card.
    """
    start_time = time.time()
    callbacks  = get_callbacks()
    llm        = get_llm(callbacks=callbacks)

    # ── Step 1: Verify RFP ────────────────────────────────────────────────────
    rfp_row = fetch_rfp(rfp_id)
    if not rfp_row:
        raise HTTPException(404, f"RFP not found: {rfp_id}")
    if not rfp_row["summary_json"]:
        raise HTTPException(202, f"RFP {rfp_id} has not been analysed yet.")

    # ── Step 2: Verify BID decision ───────────────────────────────────────────
    decision = fetch_gate_decision(rfp_id, gate=1)
    if not decision or decision["decision"] != "BID":
        raise HTTPException(
            400,
            f"Pricing requires a BID decision. "
            f"POST /api/decision/{rfp_id} with decision='BID' first."
        )

    # ── Step 3: Fetch scorer_input ────────────────────────────────────────────
    # scorer_input was produced by the analyser's Call 3 and stored separately.
    # It contains resource_requirements (verbatim role list), commercial_terms,
    # strategic_notes — everything the DECOMPOSE call needs.
    scorer_input = fetch_scorer_input(rfp_id)
    if not scorer_input:
        # Older RFPs may not have scorer_json stored separately — fall back to summary
        scorer_input = json.loads(rfp_row["summary_json"])
        logger.warning(
            f"[PRICING] scorer_json not found for {rfp_id} — using summary_json. "
            "resource_requirements may be less precise. Re-analysing the RFP will improve accuracy."
        )

    # ── Step 4: Fetch company profile ─────────────────────────────────────────
    company_profile = get_company_profile()
    if not company_profile.get("rate_card"):
        raise HTTPException(
            400,
            "No rate card found in company profile. "
            "Add one via PUT /api/company-profile."
        )

    # ── Step 5: Run the pricing agent ─────────────────────────────────────────
    try:
        pricing_data, usage = await run_pricing_estimator(
            scorer_input    = scorer_input,
            company_profile = company_profile,
            llm             = llm,
            callbacks       = callbacks,
        )
    except Exception as e:
        raise HTTPException(500, f"Pricing Estimator failed: {str(e)}")

    elapsed  = round(time.time() - start_time, 2)
    metadata = {
        "model_used":              MODEL_NAME,
        "processing_time_seconds": elapsed,
        "llm_calls":               1 if usage.get("no_pricing_data") else 2,
        "cost":                    cost_breakdown(
            usage["prompt_tokens"],
            usage["completion_tokens"]
        ),
    }

    # ── No pricing data path ──────────────────────────────────────────────────
    if pricing_data is NO_PRICING_DATA:
        reason = usage.get("reason", "No resource or staffing requirements found.")
        logger.info(f"[PRICING] {rfp_id} — no_pricing_data: {reason}")
        return JSONResponse({
            "success":         True,
            "rfp_id":          rfp_id,
            "no_pricing_data": True,
            "reason":          reason,
            "metadata":        metadata,
        })

    # ── Normal path ───────────────────────────────────────────────────────────
    estimate_id = store_pricing_estimate(rfp_id, pricing_data)
    grand_total = pricing_data.get("formatted", {}).get("grand_total", "?")
    roles_count = len(pricing_data.get("line_items", []))

    logger.info(
        f"[PRICING] {rfp_id} | {roles_count} role(s) | "
        f"grand_total={grand_total} | estimate_id={estimate_id}"
    )

    return JSONResponse({
        "success":     True,
        "rfp_id":      rfp_id,
        "estimate_id": estimate_id,
        "pricing":     pricing_data,
        "metadata":    metadata,
    })


# ── GET /api/price/{rfp_id} ──────────────────────────────────────────────────

@router.get("/price/{rfp_id}")
def get_pricing_estimate(rfp_id: str):
    rfp_row = fetch_rfp(rfp_id)
    if not rfp_row:
        raise HTTPException(404, f"RFP not found: {rfp_id}")
    estimate = fetch_pricing_estimate(rfp_id)
    if not estimate:
        raise HTTPException(404, f"No estimate for {rfp_id}. Run POST /api/price/{rfp_id}.")
    return JSONResponse({
        "rfp_id":      rfp_id,
        "estimate_id": estimate["estimate_id"],
        "created_at":  estimate["created_at"],
        "pricing":     estimate["pricing_data"],
    })


# ── POST /api/price/approve/{rfp_id} ─────────────────────────────────────────

@router.post("/price/approve/{rfp_id}")
async def approve_pricing(rfp_id: str, body: PricingApproveRequest):
    """
    Gate 3 — Human approves the pricing estimate.
    Prerequisite: Gate 2 (KB references) must be passed first.
    """
    rfp_row = fetch_rfp(rfp_id)
    if not rfp_row:
        raise HTTPException(404, f"RFP not found: {rfp_id}")

    kb_approval = fetch_kb_approval(rfp_id)
    if not kb_approval:
        raise HTTPException(400, "Gate 2 not passed. Approve KB references first.")

    pricing_to_store = body.approved_pricing
    if body.notes:
        pricing_to_store["human_approval_notes"] = body.notes

    approval_id = store_pricing_approval(rfp_id, pricing_to_store)
    grand_total = pricing_to_store.get("formatted", {}).get("grand_total", "?")

    logger.info(f"[GATE 3] {rfp_id} | grand_total={grand_total} | approval_id={approval_id}")

    return JSONResponse({
        "success":     True,
        "rfp_id":      rfp_id,
        "approval_id": approval_id,
        "grand_total": grand_total,
        "message":     "Gate 3 passed. Pricing approved. Proposal Generator unlocked.",
    })


# ── GET /api/price/approve/{rfp_id} ──────────────────────────────────────────

@router.get("/price/approve/{rfp_id}")
def get_pricing_approval(rfp_id: str):
    approval = fetch_pricing_approval(rfp_id)
    if not approval:
        raise HTTPException(404, f"Gate 3 not yet passed for {rfp_id}.")
    return JSONResponse({
        "rfp_id":           rfp_id,
        "approval_id":      approval["approval_id"],
        "approved_pricing": approval["approved_pricing"],
        "grand_total_inr":  approval["grand_total_inr"],
        "approved_at":      approval["approved_at"],
    })
