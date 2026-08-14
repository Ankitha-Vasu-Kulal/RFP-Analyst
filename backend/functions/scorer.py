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
    kb_results: dict | None = None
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
    # KB Matcher Integration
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
