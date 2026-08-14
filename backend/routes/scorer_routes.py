"""
routes/scorer_routes.py
========================
Endpoints for Win/No-Bid scoring
"""

import json
import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from functions.scorer import run_scorer
from functions.kb_matcher import run_kb_matcher

from database.db import (
    fetch_rfp,
    fetch_bid_score,
    store_bid_score,
    get_company_profile,
    update_company_profile,
    fetch_scorer_input
)

from utils.llm import get_callbacks, get_llm
from utils.tokens import cost_breakdown
from config.settings import MODEL_NAME

router = APIRouter()


@router.post("/score/{rfp_id}")
async def score_bid(rfp_id: str):

    start_time = time.time()

    # ─────────────────────────────────────────────
    # Return cached score
    # ─────────────────────────────────────────────

    existing_score = fetch_bid_score(rfp_id)

    if existing_score:

        print(f"[SCORER] Returning cached score for {rfp_id}")

        score_data = json.loads(existing_score["score_json"])

        return JSONResponse({
            "success": True,
            "rfp_id": rfp_id,
            "score_id": existing_score["score_id"],
            "overall_score": existing_score["overall_score"],
            "recommendation": existing_score["recommendation"],
            "confidence": existing_score["confidence"],
            "score": score_data,
            "cached": True,
            "metadata": {
                "model_used": "cached",
                "processing_time_seconds": 0,
                "llm_calls": 0,
                "cost": {"usd": 0},
            }
        })

    callbacks = get_callbacks()
    llm = get_llm(callbacks=callbacks)

    # ─────────────────────────────────────────────
    # Fetch RFP
    # ─────────────────────────────────────────────

    rfp_row = fetch_rfp(rfp_id)

    if not rfp_row:
        raise HTTPException(
            404,
            f"RFP not found: {rfp_id}. Run summarize first."
        )

    if not rfp_row["summary_json"]:
        raise HTTPException(
            202,
            f"RFP {rfp_id} still analysing."
        )

    # ─────────────────────────────────────────────
    # Get scoring input
    # ─────────────────────────────────────────────

    scorer_input = fetch_scorer_input(rfp_row["rfp_id"])

    if scorer_input:

        scoring_data = scorer_input

        print(f"[SCORER] Using scorer_json {rfp_id}")

    else:

        scoring_data = json.loads(rfp_row["summary_json"])

        print(
            f"[SCORER] fallback summary_json {rfp_id}"
        )

    # ─────────────────────────────────────────────
    # Company Profile
    # ─────────────────────────────────────────────

    company_profile = get_company_profile()

    # ─────────────────────────────────────────────
    # KB Matcher
    # ─────────────────────────────────────────────

    try:

        kb_results = await run_kb_matcher(
            scoring_data,
            llm=llm,
            callbacks=callbacks
        )

        print(
            f"[KB_MATCHER] rfp_id={rfp_id} "
            f"matches={kb_results.get('match_count')} "
            f"confidence={kb_results.get('confidence')}"
        )

    except Exception as e:

        print(f"[KB_MATCHER] failed {e}")

        kb_results = {
            "matches": [],
            "match_count": 0,
            "confidence": "LOW"
        }

    # ─────────────────────────────────────────────
    # Scorer
    # ─────────────────────────────────────────────

    try:

        score_data, usage = await run_scorer(
            scoring_data,
            company_profile,
            llm,
            callbacks,
            kb_results=kb_results
        )

    except Exception as e:

        raise HTTPException(
            500,
            f"Scorer failed: {str(e)}"
        )

    elapsed = round(time.time() - start_time, 2)

    # ─────────────────────────────────────────────
    # Store
    # ─────────────────────────────────────────────

    score_id = store_bid_score(
        rfp_id,
        score_data
    )

    print(
        f"[SCORER] rfp_id={rfp_id} "
        f"score={score_data.get('overall_score')} "
        f"recommendation={score_data.get('recommendation')}"
    )

    # ─────────────────────────────────────────────
    # Response
    # ─────────────────────────────────────────────

    return JSONResponse({

        "success": True,
        "rfp_id": rfp_id,
        "score_id": score_id,
        "overall_score": score_data.get("overall_score"),
        "recommendation": score_data.get("recommendation"),
        "confidence": score_data.get("confidence"),
        "score": score_data,

        "kb": kb_results,

        "metadata": {

            "model_used": MODEL_NAME,
            "processing_time_seconds": elapsed,
            "llm_calls": 2,
            "cost": cost_breakdown(
                usage["prompt_tokens"],
                usage["completion_tokens"]
            )
        }
    })


@router.get("/score/{rfp_id}")
def get_score(rfp_id: str):

    row = fetch_bid_score(rfp_id)

    if not row:

        raise HTTPException(
            404,
            f"No score found for {rfp_id}"
        )

    return JSONResponse({

        "score_id": row["score_id"],
        "rfp_id": row["rfp_id"],
        "overall_score": row["overall_score"],
        "recommendation": row["recommendation"],
        "confidence": row["confidence"],
        "scored_at": row["scored_at"],
        "score": json.loads(row["score_json"]),

    })


@router.get("/company-profile")
def read_company_profile():

    profile = get_company_profile()

    return JSONResponse({

        "profile": profile,

        "tip": (
            "Edit scoring_weights to change signal importance."
        )
    })


@router.put("/company-profile")
async def write_company_profile(request: Request):

    new_profile = await request.json()

    weights = new_profile.get("scoring_weights", {})

    if weights:

        total = sum(weights.values())

        if total != 100:

            raise HTTPException(
                400,
                f"scoring_weights must sum to 100 "
                f"(current: {total})"
            )

    update_company_profile(new_profile)

    print(
        f"[PROFILE] Updated "
        f"{new_profile.get('company_name')}"
    )

    return JSONResponse({

        "success": True,
        "message": "Profile updated",
        "profile": new_profile,

    })
