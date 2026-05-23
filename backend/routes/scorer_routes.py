# """
# routes/scorer_routes.py
# ========================
# Endpoints for the Win/No-Bid Scorer and Company Profile management.

# Endpoints:
#   POST /api/score/{rfp_id}    — run scorer for an analysed RFP
#   GET  /api/score/{rfp_id}    — fetch previously stored score
#   GET  /api/company-profile   — view current company profile
#   PUT  /api/company-profile   — update company profile
# """

# import json
# import time

# from fastapi import APIRouter, HTTPException, Request
# from fastapi.responses import JSONResponse

# from functions.scorer import run_scorer
# from database.db import (
#     fetch_rfp, fetch_bid_score, store_bid_score,
#     get_company_profile, update_company_profile
# )
# from utils.llm import get_callbacks, get_llm
# from utils.tokens import cost_breakdown
# from config.settings import MODEL_NAME

# router = APIRouter()


# @router.post("/score/{rfp_id}")
# async def score_bid(rfp_id: str):
#     """
#     Win/No-Bid Scorer endpoint.

#     Flow:
#       1. Fetch RFP summary from DB
#       2. Fetch company profile from DB
#       3. Single LLM call → score JSON
#       4. Store score in bid_scores table
#       5. Return full score with reasoning

#     Gate 1 — Human Decision:
#       The returned score + reasoning is what the human reviews at Gate 1
#       to make the bid/no-bid decision. They see:
#         - overall_score (0-100)
#         - recommendation (BID / REVIEW / NO_BID)
#         - per-signal breakdown with reasoning
#         - top 3 reasons to bid
#         - top 3 risks
#         - recommended_action (one paragraph of concrete advice)
#     """
#     start_time = time.time()
#     callbacks  = get_callbacks()
#     llm        = get_llm(callbacks=callbacks)

#     # ── Step 1: Fetch RFP summary ─────────────────────────────────────────────
#     rfp_row = fetch_rfp(rfp_id)
#     if not rfp_row:
#         raise HTTPException(
#             404,
#             f"RFP not found: {rfp_id}. Run POST /api/summarize first."
#         )
#     if not rfp_row["summary_json"]:
#         raise HTTPException(
#             202,
#             f"RFP {rfp_id} is still being analysed. Try again in a moment."
#         )

#     summary = json.loads(rfp_row["summary_json"])

#     # ── Step 2: Fetch company profile ─────────────────────────────────────────
#     company_profile = get_company_profile()

#     # ── Step 3: Run scorer — single LLM call ─────────────────────────────────
#     try:
#         score_data, usage = await run_scorer(
#             summary, company_profile, llm, callbacks
#         )
#     except Exception as e:
#         raise HTTPException(500, f"Scorer failed: {str(e)}")

#     elapsed = round(time.time() - start_time, 2)

#     # ── Step 4: Store score ───────────────────────────────────────────────────
#     score_id = store_bid_score(rfp_id, score_data)
#     print(
#         f"[SCORER] rfp_id={rfp_id} | "
#         f"score={score_data.get('overall_score')} | "
#         f"recommendation={score_data.get('recommendation')}"
#     )

#     # ── Step 5: Return response ───────────────────────────────────────────────
#     return JSONResponse({
#         "success":        True,
#         "rfp_id":         rfp_id,
#         "score_id":       score_id,
#         "overall_score":  score_data.get("overall_score"),
#         "recommendation": score_data.get("recommendation"),
#         "confidence":     score_data.get("confidence"),
#         "score":          score_data,
#         "metadata": {
#             "model_used":              MODEL_NAME,
#             "processing_time_seconds": elapsed,
#             "llm_calls":               1,
#             "cost":                    cost_breakdown(
#                 usage["prompt_tokens"],
#                 usage["completion_tokens"]
#             ),
#         }
#     })


# @router.get("/score/{rfp_id}")
# def get_score(rfp_id: str):
#     """
#     Fetch the most recent bid score for an RFP.
#     Returns 404 if not yet scored — run POST /api/score/{rfp_id} first.
#     """
#     row = fetch_bid_score(rfp_id)
#     if not row:
#         raise HTTPException(
#             404,
#             f"No score found for {rfp_id}. "
#             f"Run POST /api/score/{rfp_id} to generate one."
#         )

#     return JSONResponse({
#         "score_id":       row["score_id"],
#         "rfp_id":         row["rfp_id"],
#         "overall_score":  row["overall_score"],
#         "recommendation": row["recommendation"],
#         "confidence":     row["confidence"],
#         "scored_at":      row["scored_at"],
#         "score":          json.loads(row["score_json"]),
#     })


# @router.get("/company-profile")
# def read_company_profile():
#     """
#     Return the current company profile used for scoring.

#     This is the vendor's own profile — their capabilities, certifications,
#     deal size limits, sector focus, and scoring weights.
#     The scorer reads this and compares it against the RFP summary to
#     calculate the fit score.

#     Edit via PUT /api/company-profile to customise for your company.
#     """
#     profile = get_company_profile()
#     return JSONResponse({
#         "profile": profile,
#         "tip": (
#             "Edit scoring_weights to change how each signal is weighted. "
#             "Weights must sum to 100. "
#             "Edit thresholds to change BID/REVIEW/NO_BID cutoffs."
#         )
#     })


# @router.put("/company-profile")
# async def write_company_profile(request: Request):
#     """
#     Update the company profile.

#     Send a complete JSON body with the updated profile.
#     Validates that scoring_weights sum to exactly 100.
#     The scorer uses this new profile for all subsequent calls immediately.

#     To reset to the default NovaSpark test profile, DELETE the row in
#     company_profiles and restart the server — it will be reseeded.
#     """
#     new_profile = await request.json()

#     # Validate weights sum to 100
#     weights = new_profile.get("scoring_weights", {})
#     if weights:
#         total = sum(weights.values())
#         if total != 100:
#             raise HTTPException(
#                 400,
#                 f"scoring_weights must sum to 100. "
#                 f"Current sum: {total}. Adjust and retry."
#             )

#     update_company_profile(new_profile)
#     print(f"[PROFILE] Updated — company: {new_profile.get('company_name')}")

#     return JSONResponse({
#         "success": True,
#         "message": "Profile updated. All future scoring calls will use this profile.",
#         "profile": new_profile,
#     })
# """
# routes/scorer_routes.py
# ========================
# Endpoints for the Win/No-Bid Scorer and Company Profile management.

# Endpoints:
#   POST /api/score/{rfp_id}    — run scorer for an analysed RFP
#   GET  /api/score/{rfp_id}    — fetch previously stored score
#   GET  /api/company-profile   — view current company profile
#   PUT  /api/company-profile   — update company profile
# """

# import json
# import time

# from fastapi import APIRouter, HTTPException, Request
# from fastapi.responses import JSONResponse

# from functions.scorer import run_scorer
# from database.db import (
#     fetch_rfp, fetch_bid_score, store_bid_score,
#     get_company_profile, update_company_profile,
#     fetch_scorer_input
# )
# from utils.llm import get_callbacks, get_llm
# from utils.tokens import cost_breakdown
# from config.settings import MODEL_NAME

# router = APIRouter()


# @router.post("/score/{rfp_id}")
# async def score_bid(rfp_id: str):
#     """
#     Win/No-Bid Scorer endpoint.

#     Flow:
#       1. Fetch RFP summary from DB
#       2. Fetch company profile from DB
#       3. Single LLM call → score JSON
#       4. Store score in bid_scores table
#       5. Return full score with reasoning

#     Gate 1 — Human Decision:
#       The returned score + reasoning is what the human reviews at Gate 1
#       to make the bid/no-bid decision. They see:
#         - overall_score (0-100)
#         - recommendation (BID / REVIEW / NO_BID)
#         - per-signal breakdown with reasoning
#         - top 3 reasons to bid
#         - top 3 risks
#         - recommended_action (one paragraph of concrete advice)
#     """
#     start_time = time.time()

#     # ── Step 0: Return cached score if one already exists ────────────────────
#     # The score should be stable for a given rfp_id — re-running the LLM
#     # on the same summary produces slightly different numbers each time
#     # because language models are non-deterministic even at temperature=0.
#     # Cache the first score and always return it for the same rfp_id.
#     existing_score = fetch_bid_score(rfp_id)
#     if existing_score:
#         print(f"[SCORER] Returning cached score for rfp_id={rfp_id}")
#         score_data = json.loads(existing_score["score_json"])
#         return JSONResponse({
#             "success":        True,
#             "rfp_id":         rfp_id,
#             "score_id":       existing_score["score_id"],
#             "overall_score":  existing_score["overall_score"],
#             "recommendation": existing_score["recommendation"],
#             "confidence":     existing_score["confidence"],
#             "score":          score_data,
#             "cached":         True,
#             "metadata": {
#                 "model_used":              "cached",
#                 "processing_time_seconds": 0,
#                 "llm_calls":               0,
#                 "cost":                    {"usd": 0},
#             }
#         })

#     callbacks  = get_callbacks()
#     llm        = get_llm(callbacks=callbacks)

#     # ── Step 1: Fetch RFP summary ─────────────────────────────────────────────
#     rfp_row = fetch_rfp(rfp_id)
#     if not rfp_row:
#         raise HTTPException(
#             404,
#             f"RFP not found: {rfp_id}. Run POST /api/summarize first."
#         )
#     if not rfp_row["summary_json"]:
#         raise HTTPException(
#             202,
#             f"RFP {rfp_id} is still being analysed. Try again in a moment."
#         )

#     # ── Step 2: Get scorer input ─────────────────────────────────────────────
#     # Prefer scorer_json (verbatim extracted clauses) over summary_json.
#     # scorer_json is produced by the analyser in Call 3 specifically for
#     # the scorer — it has exact eligibility clauses, penalty percentages,
#     # evaluation marks etc. without any summarisation loss.
#     # Falls back to summary_json for RFPs analysed before this feature.
#     scorer_input = fetch_scorer_input(rfp_row["rfp_id"])
#     if scorer_input:
#         scoring_data = scorer_input
#         print(f"[SCORER] Using scorer_json for rfp_id={rfp_id}")
#     else:
#         scoring_data = json.loads(rfp_row["summary_json"])
#         print(f"[SCORER] scorer_json not found — falling back to summary_json for rfp_id={rfp_id}")

#     # ── Step 3: Fetch company profile ─────────────────────────────────────────
#     company_profile = get_company_profile()

#     # ── Step 4: Run scorer — single LLM call ─────────────────────────────────
#     try:
#         score_data, usage = await run_scorer(
#             scoring_data, company_profile, llm, callbacks
#         )
#     except Exception as e:
#         raise HTTPException(500, f"Scorer failed: {str(e)}")

#     elapsed = round(time.time() - start_time, 2)

#     # ── Step 4: Store score ───────────────────────────────────────────────────
#     score_id = store_bid_score(rfp_id, score_data)
#     print(
#         f"[SCORER] rfp_id={rfp_id} | "
#         f"score={score_data.get('overall_score')} | "
#         f"recommendation={score_data.get('recommendation')}"
#     )

#     # ── Step 5: Return response ───────────────────────────────────────────────
#     return JSONResponse({
#         "success":        True,
#         "rfp_id":         rfp_id,
#         "score_id":       score_id,
#         "overall_score":  score_data.get("overall_score"),
#         "recommendation": score_data.get("recommendation"),
#         "confidence":     score_data.get("confidence"),
#         "score":          score_data,
#         "metadata": {
#             "model_used":              MODEL_NAME,
#             "processing_time_seconds": elapsed,
#             "llm_calls":               1,
#             "cost":                    cost_breakdown(
#                 usage["prompt_tokens"],
#                 usage["completion_tokens"]
#             ),
#         }
#     })


# @router.get("/score/{rfp_id}")
# def get_score(rfp_id: str):
#     """
#     Fetch the most recent bid score for an RFP.
#     Returns 404 if not yet scored — run POST /api/score/{rfp_id} first.
#     """
#     row = fetch_bid_score(rfp_id)
#     if not row:
#         raise HTTPException(
#             404,
#             f"No score found for {rfp_id}. "
#             f"Run POST /api/score/{rfp_id} to generate one."
#         )

#     return JSONResponse({
#         "score_id":       row["score_id"],
#         "rfp_id":         row["rfp_id"],
#         "overall_score":  row["overall_score"],
#         "recommendation": row["recommendation"],
#         "confidence":     row["confidence"],
#         "scored_at":      row["scored_at"],
#         "score":          json.loads(row["score_json"]),
#     })


# @router.get("/company-profile")
# def read_company_profile():
#     """
#     Return the current company profile used for scoring.

#     This is the vendor's own profile — their capabilities, certifications,
#     deal size limits, sector focus, and scoring weights.
#     The scorer reads this and compares it against the RFP summary to
#     calculate the fit score.

#     Edit via PUT /api/company-profile to customise for your company.
#     """
#     profile = get_company_profile()
#     return JSONResponse({
#         "profile": profile,
#         "tip": (
#             "Edit scoring_weights to change how each signal is weighted. "
#             "Weights must sum to 100. "
#             "Edit thresholds to change BID/REVIEW/NO_BID cutoffs."
#         )
#     })


# @router.put("/company-profile")
# async def write_company_profile(request: Request):
#     """
#     Update the company profile.

#     Send a complete JSON body with the updated profile.
#     Validates that scoring_weights sum to exactly 100.
#     The scorer uses this new profile for all subsequent calls immediately.

#     To reset to the default NovaSpark test profile, DELETE the row in
#     company_profiles and restart the server — it will be reseeded.
#     """
#     new_profile = await request.json()

#     # Validate weights sum to 100
#     weights = new_profile.get("scoring_weights", {})
#     if weights:
#         total = sum(weights.values())
#         if total != 100:
#             raise HTTPException(
#                 400,
#                 f"scoring_weights must sum to 100. "
#                 f"Current sum: {total}. Adjust and retry."
#             )

#     update_company_profile(new_profile)
#     print(f"[PROFILE] Updated — company: {new_profile.get('company_name')}")

#     return JSONResponse({
#         "success": True,
#         "message": "Profile updated. All future scoring calls will use this profile.",
#         "profile": new_profile,
#     })


# """
# routes/scorer_routes.py
# ========================
# Endpoints for the Win/No-Bid Scorer and Company Profile management.

# Endpoints:
#   POST /api/score/{rfp_id}    — run scorer for an analysed RFP
#   GET  /api/score/{rfp_id}    — fetch previously stored score
#   GET  /api/company-profile   — view current company profile
#   PUT  /api/company-profile   — update company profile
# """

# import json
# import time

# from fastapi import APIRouter, HTTPException, Request
# from fastapi.responses import JSONResponse

# from functions.scorer import run_scorer
# from functions.kb_matcher import run_kb_matcher   # ✅ NEW

# from database.db import (
#     fetch_rfp, fetch_bid_score, store_bid_score,
#     get_company_profile, update_company_profile,
#     fetch_scorer_input
# )

# from utils.llm import get_callbacks, get_llm
# from utils.tokens import cost_breakdown
# from config.settings import MODEL_NAME

# router = APIRouter()


# @router.post("/score/{rfp_id}")
# async def score_bid(rfp_id: str):
#     """
#     Win/No-Bid Scorer endpoint.

#     Production Flow:
#       1. Fetch RFP summary
#       2. Fetch scorer input
#       3. Run KB matcher
#       4. Run scorer
#       5. Store score
#       6. Return response
#     """

#     start_time = time.time()

#     # ── Step 0: Return cached score if exists ───────────────────────────────
#     existing_score = fetch_bid_score(rfp_id)
#     if existing_score:
#         print(f"[SCORER] Returning cached score for rfp_id={rfp_id}")
#         score_data = json.loads(existing_score["score_json"])

#         return JSONResponse({
#             "success": True,
#             "rfp_id": rfp_id,
#             "score_id": existing_score["score_id"],
#             "overall_score": existing_score["overall_score"],
#             "recommendation": existing_score["recommendation"],
#             "confidence": existing_score["confidence"],
#             "score": score_data,
#             "cached": True,
#             "metadata": {
#                 "model_used": "cached",
#                 "processing_time_seconds": 0,
#                 "llm_calls": 0,
#                 "cost": {"usd": 0},
#             }
#         })

#     callbacks = get_callbacks()
#     llm = get_llm(callbacks=callbacks)

#     # ── Step 1: Fetch RFP summary ───────────────────────────────────────────
#     rfp_row = fetch_rfp(rfp_id)
#     if not rfp_row:
#         raise HTTPException(
#             404,
#             f"RFP not found: {rfp_id}. Run POST /api/summarize first."
#         )

#     if not rfp_row["summary_json"]:
#         raise HTTPException(
#             202,
#             f"RFP {rfp_id} is still being analysed. Try again in a moment."
#         )

#     # ── Step 2: Get scorer input ────────────────────────────────────────────
#     scorer_input = fetch_scorer_input(rfp_row["rfp_id"])

#     if scorer_input:
#         scoring_data = scorer_input
#         print(f"[SCORER] Using scorer_json for rfp_id={rfp_id}")
#     else:
#         scoring_data = json.loads(rfp_row["summary_json"])
#         print(
#             f"[SCORER] scorer_json not found — "
#             f"falling back to summary_json for rfp_id={rfp_id}"
#         )

#     # ── Step 3: Fetch company profile ───────────────────────────────────────
#     company_profile = get_company_profile()

#     # ── Step 4: Run KB Matcher ──────────────────────────────────────────────
#     try:
#         kb_results = await run_kb_matcher(
#             scoring_data,
#             llm=llm,
#             callbacks=callbacks
#         )

#         print(
#             f"[KB_MATCHER] rfp_id={rfp_id} | "
#             f"matches={kb_results.get('match_count', 0)} | "
#             f"confidence={kb_results.get('confidence')}"
#         )

#     except Exception as e:
#         raise HTTPException(500, f"KB Matcher failed: {str(e)}")

#     # ── Step 5: Run scorer ──────────────────────────────────────────────────
#     try:
#         score_data, usage = await run_scorer(
#             scoring_data,
#             company_profile,
#             kb_results,
#             llm,
#             callbacks
#         )

#     except Exception as e:
#         raise HTTPException(500, f"Scorer failed: {str(e)}")

#     elapsed = round(time.time() - start_time, 2)

#     # ── Step 6: Store score ─────────────────────────────────────────────────
#     score_id = store_bid_score(rfp_id, score_data)

#     print(
#         f"[SCORER] rfp_id={rfp_id} | "
#         f"score={score_data.get('overall_score')} | "
#         f"recommendation={score_data.get('recommendation')}"
#     )

#     # ── Step 7: Return response ─────────────────────────────────────────────
#     return JSONResponse({
#         "success": True,
#         "rfp_id": rfp_id,
#         "score_id": score_id,
#         "overall_score": score_data.get("overall_score"),
#         "recommendation": score_data.get("recommendation"),
#         "confidence": score_data.get("confidence"),
#         "score": score_data,
#         "metadata": {
#             "model_used": MODEL_NAME,
#             "processing_time_seconds": elapsed,
#             "llm_calls": 2,   # KB matcher + scorer
#             "cost": cost_breakdown(
#                 usage["prompt_tokens"],
#                 usage["completion_tokens"]
#             ),
#         }
#     })


# @router.get("/score/{rfp_id}")
# def get_score(rfp_id: str):

#     row = fetch_bid_score(rfp_id)

#     if not row:
#         raise HTTPException(
#             404,
#             f"No score found for {rfp_id}. "
#             f"Run POST /api/score/{rfp_id} first."
#         )

#     return JSONResponse({
#         "score_id": row["score_id"],
#         "rfp_id": row["rfp_id"],
#         "overall_score": row["overall_score"],
#         "recommendation": row["recommendation"],
#         "confidence": row["confidence"],
#         "scored_at": row["scored_at"],
#         "score": json.loads(row["score_json"]),
#     })


# @router.get("/company-profile")
# def read_company_profile():

#     profile = get_company_profile()

#     return JSONResponse({
#         "profile": profile,
#         "tip": (
#             "Edit scoring_weights to change how each signal is weighted. "
#             "Weights must sum to 100. "
#             "Edit thresholds to change BID/REVIEW/NO_BID cutoffs."
#         )
#     })


# @router.put("/company-profile")
# async def write_company_profile(request: Request):

#     new_profile = await request.json()

#     weights = new_profile.get("scoring_weights", {})
#     if weights:
#         total = sum(weights.values())
#         if total != 100:
#             raise HTTPException(
#                 400,
#                 f"scoring_weights must sum to 100. "
#                 f"Current sum: {total}. Adjust and retry."
#             )

#     update_company_profile(new_profile)

#     print(f"[PROFILE] Updated — company: {new_profile.get('company_name')}")

#     return JSONResponse({
#         "success": True,
#         "message": "Profile updated. All future scoring calls will use this profile.",
#         "profile": new_profile,
#     })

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
            kb_results=kb_results   #  FIXED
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

        "kb": kb_results,   # ⭐ NEW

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