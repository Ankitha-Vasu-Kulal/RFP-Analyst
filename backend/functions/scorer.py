# """
# functions/scorer.py
# ====================
# Win/No-Bid Scorer — single LLM call function.

# Responsibility:
#   Evaluates an RFP summary against the vendor's company profile
#   and returns a score 0-100 with per-signal reasoning and recommendation.

# Why a function not an agent?
#   Everything needed is already structured:
#     - Summary JSON has requirements, budget, qualifications, red flags
#     - Profile JSON has weights, thresholds, hard filters
#   No tool calls, no loops, no search needed.
#   One call in → one structured result out = function.

# Cost: ~$0.001 per call (roughly 3,000 input + 800 output tokens)
# """

# import json

# from langchain_openai import ChatOpenAI
# from langchain_core.prompts import ChatPromptTemplate

# from prompts.scorer_prompts import SCORER_SYSTEM_PROMPT, SCORER_USER_PROMPT
# from agents.rfp_analyser import parse_llm_json
# from utils.tokens import count_tokens


# async def run_scorer(summary: dict, company_profile: dict,
#                      llm: ChatOpenAI, callbacks: list) -> tuple:
#     """
#     Run the Win/No-Bid scorer.

#     Args:
#       summary:         Structured RFP summary from the analyser
#       company_profile: Vendor's profile from the DB
#       llm:             Configured ChatOpenAI instance
#       callbacks:       LangSmith tracer list (empty if not configured)

#     Returns: (score_dict, usage_dict)

#     score_dict contains:
#       overall_score         — integer 0-100
#       recommendation        — "BID" | "REVIEW" | "NO_BID"
#       confidence            — "HIGH" | "MEDIUM" | "LOW"
#       hard_filter_passed    — bool
#       hard_filter_failure_reason — string or null
#       signals               — per-signal score + reasoning dict
#       top_reasons_to_bid    — list of 3 strings
#       top_risks             — list of 3 strings
#       recommended_action    — paragraph of advice for decision-maker

#     Called by: POST /api/score/{rfp_id} route handler
#     """
#     prompt = ChatPromptTemplate.from_messages([
#         ("system", SCORER_SYSTEM_PROMPT),
#         ("human",  SCORER_USER_PROMPT),
#     ])

#     response = await (prompt | llm).ainvoke(
#         {
#             "company_profile": json.dumps(company_profile, indent=2),
#             "rfp_summary":     json.dumps(summary, indent=2),
#         },
#         config={"callbacks": callbacks}
#     )

#     usage      = response.response_metadata.get("token_usage", {})
#     score_data = parse_llm_json(response.content)

#     return score_data, {
#         "prompt_tokens":     usage.get("prompt_tokens",     count_tokens(str(summary))),
#         "completion_tokens": usage.get("completion_tokens", count_tokens(response.content)),
#     }


# """
# functions/scorer.py
# ====================
# Win/No-Bid Scorer — single LLM call function.

# Responsibility:
#   Evaluates an RFP summary against the vendor's company profile
#   and returns a score 0-100 with per-signal reasoning and recommendation.

# Why a function not an agent?
#   Everything needed is already structured:
#     - Summary JSON has requirements, budget, qualifications, red flags
#     - Profile JSON has weights, thresholds, hard filters
#   No tool calls, no loops, no search needed.
#   One call in → one structured result out = function.

# Cost: ~$0.001 per call (roughly 3,000 input + 800 output tokens)
# """

# import json

# from langchain_openai import ChatOpenAI
# from langchain_core.prompts import ChatPromptTemplate

# from prompts.scorer_prompts import SCORER_SYSTEM_PROMPT, SCORER_USER_PROMPT
# from agents.rfp_analyser import parse_llm_json
# from utils.tokens import count_tokens


# async def run_scorer(summary: dict, company_profile: dict,
#                      llm: ChatOpenAI, callbacks: list) -> tuple:
#     """
#     Run the Win/No-Bid scorer.

#     Args:
#       summary:         Structured RFP summary from the analyser
#       company_profile: Vendor's profile from the DB
#       llm:             Configured ChatOpenAI instance
#       callbacks:       LangSmith tracer list (empty if not configured)

#     Returns: (score_dict, usage_dict)

#     score_dict contains:
#       overall_score         — integer 0-100
#       recommendation        — "BID" | "REVIEW" | "NO_BID"
#       confidence            — "HIGH" | "MEDIUM" | "LOW"
#       hard_filter_passed    — bool
#       hard_filter_failure_reason — string or null
#       signals               — per-signal score + reasoning dict
#       top_reasons_to_bid    — list of 3 strings
#       top_risks             — list of 3 strings
#       recommended_action    — paragraph of advice for decision-maker

#     Called by: POST /api/score/{rfp_id} route handler
#     """
#     prompt = ChatPromptTemplate.from_messages([
#         ("system", SCORER_SYSTEM_PROMPT),
#         ("human",  SCORER_USER_PROMPT),
#     ])

#     response = await (prompt | llm).ainvoke(
#         {
#             "company_profile": json.dumps(company_profile, indent=2),
#             "rfp_summary":     json.dumps(summary, indent=2),
#         },
#         config={"callbacks": callbacks}
#     )

#     usage      = response.response_metadata.get("token_usage", {})
#     score_data = parse_llm_json(response.content)

#     # ── Safety net: recalculate overall_score from signals if LLM returned 0 ──
#     # The LLM sometimes copies the placeholder value 0 from the prompt template
#     # instead of summing the actual signal scores. We detect and fix this here
#     # so the frontend always shows the correct number regardless of LLM behaviour.
#     # reported_score = score_data.get("overall_score", 0)
#     # signals        = score_data.get("signals", {})

#     # if signals:
#     #     calculated_score = sum(
#     #         sig.get("score", 0)
#     #         for sig in signals.values()
#     #         if isinstance(sig, dict)
#     #     )
#     #     # Use calculated sum if:
#     #     #   - LLM returned 0 but signals have real scores, OR
#     #     #   - LLM score differs from signal sum by more than 5 (rounding/error)
#     #     if reported_score == 0 and calculated_score > 0:
#     #         print(f"[SCORER] overall_score was 0 — recalculated from signals: {calculated_score}")
#     #         score_data["overall_score"] = calculated_score
#     #     elif abs(reported_score - calculated_score) > 5:
#     #         print(f"[SCORER] overall_score mismatch: reported={reported_score}, "
#     #               f"calculated={calculated_score} — using calculated")
#     #         score_data["overall_score"] = calculated_score

#         # ── Safety net: validate signals + recalculate overall_score ──
#     reported_score = score_data.get("overall_score", 0)
#     signals        = score_data.get("signals", {})

#     validated_total = 0

#     if signals:
#         for name, sig in signals.items():
#             if not isinstance(sig, dict):
#                 continue

#             score     = sig.get("score", 0)
#             max_score = sig.get("max_score", 0)

#             # Clamp invalid values
#             if score > max_score:
#                 print(f"[SCORER] Clamping {name}: {score} -> {max_score}")
#                 score = max_score

#             # Prevent negative scores
#             if score < 0:
#                 print(f"[SCORER] Negative score detected {name}: {score} -> 0")
#                 score = 0

#             # Write back validated score
#             sig["score"] = score

#             validated_total += score

#         calculated_score = validated_total

#         # Fix mismatch
#         if reported_score == 0 and calculated_score > 0:
#             print(f"[SCORER] overall_score was 0 — recalculated: {calculated_score}")
#             score_data["overall_score"] = calculated_score

#         elif abs(reported_score - calculated_score) > 2:
#             print(f"[SCORER] overall_score mismatch: reported={reported_score}, "
#                   f"calculated={calculated_score} — using calculated")
#             score_data["overall_score"] = calculated_score

#     # ── Remove internal _check field if LLM included it ─────────────────────
#     if "_check" in score_data.get("signals", {}):
#         del score_data["signals"]["_check"]

#     # ── Recalculate recommendation from final overall_score ──────────────────
#     thresholds   = company_profile.get("thresholds", {})
#     bid_thresh   = thresholds.get("bid_threshold",    60)
#     rev_thresh   = thresholds.get("review_threshold", 35)
#     final_score  = score_data["overall_score"]

#     if score_data.get("hard_filter_passed", True):
#         if final_score >= bid_thresh:
#             score_data["recommendation"] = "BID"
#         elif final_score >= rev_thresh:
#             score_data["recommendation"] = "REVIEW"
#         else:
#             score_data["recommendation"] = "NO_BID"

#     return score_data, {
#         "prompt_tokens":     usage.get("prompt_tokens",     count_tokens(str(summary))),
#         "completion_tokens": usage.get("completion_tokens", count_tokens(response.content)),
#     }


"""
functions/scorer.py
====================
Win/No-Bid Scorer — single LLM call function.
"""

import json

from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate

from prompts.scorer_prompts import SCORER_SYSTEM_PROMPT, SCORER_USER_PROMPT
from agents.rfp_analyser import parse_llm_json
from utils.tokens import count_tokens


async def run_scorer(
    summary: dict,
    company_profile: dict,
    llm: ChatOpenAI,
    callbacks: list,
    kb_results: dict | None = None   # ⭐ NEW
) -> tuple:
    """
    Run Win/No-Bid scorer
    """

    print("[SCORER] Starting scoring...")

    prompt = ChatPromptTemplate.from_messages([
        ("system", SCORER_SYSTEM_PROMPT),
        ("human",  SCORER_USER_PROMPT),
    ])

    response = await (prompt | llm).ainvoke(
        {
            "company_profile": json.dumps(company_profile, indent=2),
            "rfp_summary":     json.dumps(summary, indent=2),
        },
        config={"callbacks": callbacks}
    )

    usage = response.response_metadata.get("token_usage", {})

    score_data = parse_llm_json(response.content)

    # ─────────────────────────────────────────────────────────────
    # Validate Signals + Clamp Scores
    # ─────────────────────────────────────────────────────────────

    reported_score = score_data.get("overall_score", 0)
    signals = score_data.get("signals", {})

    validated_total = 0

    if signals:
        for name, sig in signals.items():

            if not isinstance(sig, dict):
                continue

            score = sig.get("score", 0)
            max_score = sig.get("max_score", 0)

            # Clamp over max
            if score > max_score:
                print(f"[SCORER] Clamping {name}: {score} -> {max_score}")
                score = max_score

            # Prevent negative
            if score < 0:
                print(f"[SCORER] Negative {name}: {score} -> 0")
                score = 0

            sig["score"] = score
            validated_total += score

    calculated_score = validated_total

    # Fix mismatch
    if reported_score == 0 and calculated_score > 0:
        print(f"[SCORER] overall_score was 0 — recalculated: {calculated_score}")
        score_data["overall_score"] = calculated_score

    elif abs(reported_score - calculated_score) > 2:
        print(
            f"[SCORER] overall_score mismatch: "
            f"reported={reported_score}, calculated={calculated_score}"
        )
        score_data["overall_score"] = calculated_score

    # ─────────────────────────────────────────────────────────────
    # KB Matcher Integration ⭐
    # ─────────────────────────────────────────────────────────────

    if kb_results:

        confidence = kb_results.get("confidence", "LOW")
        match_count = kb_results.get("match_count", 0)

        print(
            f"[SCORER] KB matches={match_count} "
            f"confidence={confidence}"
        )

        # Adjust Sector Experience using KB
        sector_signal = score_data.get("signals", {}).get("sector_experience")

        if sector_signal:

            max_score = sector_signal.get("max_score", 20)
            current_score = sector_signal.get("score", 0)

            if confidence == "HIGH":
                bonus = min(3, max_score - current_score)

            elif confidence == "MEDIUM":
                bonus = min(1, max_score - current_score)

            else:
                bonus = 0

            if bonus > 0:
                print(f"[SCORER] KB bonus applied: +{bonus}")

                sector_signal["score"] += bonus

                score_data["overall_score"] += bonus

    # ─────────────────────────────────────────────────────────────
    # Remove internal fields
    # ─────────────────────────────────────────────────────────────

    if "_check" in score_data.get("signals", {}):
        del score_data["signals"]["_check"]

    # ─────────────────────────────────────────────────────────────
    # Clamp final score 0-100
    # ─────────────────────────────────────────────────────────────

    final_score = score_data.get("overall_score", 0)

    if final_score > 100:
        print(f"[SCORER] Final score exceeded 100 → clamped")
        final_score = 100

    if final_score < 0:
        final_score = 0

    score_data["overall_score"] = final_score

    # ─────────────────────────────────────────────────────────────
    # Recommendation
    # ─────────────────────────────────────────────────────────────

    thresholds = company_profile.get("thresholds", {})

    bid_thresh = thresholds.get("bid_threshold", 60)
    review_thresh = thresholds.get("review_threshold", 35)

    if score_data.get("hard_filter_passed", True):

        if final_score >= bid_thresh:
            recommendation = "BID"

        elif final_score >= review_thresh:
            recommendation = "REVIEW"

        else:
            recommendation = "NO_BID"

    else:
        recommendation = "NO_BID"

    score_data["recommendation"] = recommendation

    # ─────────────────────────────────────────────────────────────
    # Confidence Calculation
    # ─────────────────────────────────────────────────────────────

    if final_score >= 75:
        confidence = "HIGH"
    elif final_score >= 45:
        confidence = "MEDIUM"
    else:
        confidence = "LOW"

    score_data["confidence"] = confidence

    print(
        f"[SCORER] Final Score={final_score} "
        f"Recommendation={recommendation} "
        f"Confidence={confidence}"
    )

    return score_data, {
        "prompt_tokens": usage.get(
            "prompt_tokens",
            count_tokens(str(summary))
        ),
        "completion_tokens": usage.get(
            "completion_tokens",
            count_tokens(response.content)
        ),
    }