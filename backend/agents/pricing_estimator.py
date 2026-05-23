# """
# agents/pricing_estimator.py
# ============================
# Pricing Estimator — 2-call agent.

# Why 2 calls?
#   Call 1 — DECOMPOSE: reads RFP resource requirements, produces structured
#             work breakdown (roles, counts, months, person-months).
#             This is a reasoning step — the LLM needs to interpret the RFP
#             and map roles to the rate card keys.

#   Call 2 — PRICE: takes the structured work breakdown + rate card and
#             applies arithmetic to produce the commercial pricing table.
#             The LLM is better at formatting and structuring the output
#             than doing raw multiplication in one unguided call.

# Why not 1 call?
#   A single call combining interpretation + arithmetic on 9 roles
#   produces unreliable totals. Splitting into decompose → price
#   gives the model structured input for the math step and
#   dramatically improves accuracy.

# Called by: POST /api/price/{rfp_id}
# """

# import json

# from langchain_openai import ChatOpenAI
# from langchain_core.prompts import ChatPromptTemplate

# from prompts.pricing_prompts import (
#     DECOMPOSE_SYSTEM_PROMPT, DECOMPOSE_USER_PROMPT,
#     PRICE_SYSTEM_PROMPT,    PRICE_USER_PROMPT,
# )
# from agents.rfp_analyser import parse_llm_json
# from utils.tokens import count_tokens


# async def run_pricing_estimator(
#     scorer_input: dict,
#     company_profile: dict,
#     llm: ChatOpenAI,
#     callbacks: list,
# ) -> tuple:
#     """
#     Run the 2-call Pricing Estimator agent.

#     Args:
#       scorer_input:    scorer_json from the analyser — has verbatim resource
#                        requirements, contract period, scope details
#       company_profile: company profile from DB — has rate_card and pricing_config
#       llm:             configured ChatOpenAI instance
#       callbacks:       LangSmith tracer list

#     Returns: (pricing_dict, usage_dict)

#     pricing_dict contains:
#       work_breakdown    — list of roles with person-months
#       line_items        — priced line items
#       summary           — totals with margin, contingency, GST
#       formatted         — human-readable amounts (Rs. X Crores)
#       pricing_notes     — assumptions made

#     Called by: POST /api/price/{rfp_id}
#     """
#     rate_card      = company_profile.get("rate_card", {})
#     pricing_config = company_profile.get("pricing_config", {
#         "margin_percent": 22,
#         "contingency_percent": 5,
#         "gst_percent": 18,
#         "currency": "INR",
#     })

#     total_input  = 0
#     total_output = 0

#     # ── Call 1: Decompose scope into work breakdown ───────────────────────────
#     # Feed the scorer_input which has verbatim resource requirements,
#     # contract period, deployment locations — everything needed to
#     # understand what resources are needed and for how long.

#     decompose_prompt = ChatPromptTemplate.from_messages([
#         ("system", DECOMPOSE_SYSTEM_PROMPT),
#         ("human",  DECOMPOSE_USER_PROMPT),
#     ])

#     decompose_response = await (decompose_prompt | llm).ainvoke(
#         {"scorer_input": json.dumps(scorer_input, indent=2)},
#         config={"callbacks": callbacks}
#     )

#     d_usage       = decompose_response.response_metadata.get("token_usage", {})
#     total_input  += d_usage.get("prompt_tokens",     count_tokens(str(scorer_input)))
#     total_output += d_usage.get("completion_tokens", count_tokens(decompose_response.content))

#     work_breakdown = parse_llm_json(decompose_response.content)
#     print(f"[PRICING] Call 1 done — {work_breakdown.get('total_resources', '?')} resources, "
#           f"{work_breakdown.get('total_person_months', '?')} person-months")

#     # ── Call 2: Apply rate card and build pricing table ───────────────────────
#     # The work breakdown is now structured — each role has a role_key that
#     # maps to the rate card. The LLM applies the rates and calculates totals
#     # with margin, contingency, and GST.

#     price_prompt = ChatPromptTemplate.from_messages([
#         ("system", PRICE_SYSTEM_PROMPT),
#         ("human",  PRICE_USER_PROMPT),
#     ])

#     price_response = await (price_prompt | llm).ainvoke(
#         {
#             "work_breakdown":  json.dumps(work_breakdown, indent=2),
#             "rate_card":       json.dumps(rate_card, indent=2),
#             "pricing_config":  json.dumps(pricing_config, indent=2),
#         },
#         config={"callbacks": callbacks}
#     )

#     p_usage       = price_response.response_metadata.get("token_usage", {})
#     total_input  += p_usage.get("prompt_tokens",     count_tokens(str(work_breakdown)))
#     total_output += p_usage.get("completion_tokens", count_tokens(price_response.content))

#     pricing_table = parse_llm_json(price_response.content)
#     print(f"[PRICING] Call 2 done — Grand total: "
#           f"{pricing_table.get('formatted', {}).get('grand_total', '?')}")

#     # ── Combine both outputs ──────────────────────────────────────────────────
#     result = {
#         "work_breakdown":  work_breakdown,
#         "line_items":      pricing_table.get("line_items", []),
#         "summary":         pricing_table.get("summary", {}),
#         "formatted":       pricing_table.get("formatted", {}),
#         "pricing_notes":   pricing_table.get("pricing_notes", ""),
#         "scope_notes":     work_breakdown.get("scope_notes", ""),
#     }

#     return result, {
#         "prompt_tokens":     total_input,
#         "completion_tokens": total_output,
#     }


# """
# agents/pricing_estimator.py
# ============================
# Pricing Estimator — 2-call agent.

# Why 2 calls?
#   Call 1 — DECOMPOSE: reads RFP resource requirements, produces a structured
#             work breakdown (roles, counts, months, person-months).
#             The LLM interprets each distinct role from the RFP and maps it
#             to a rate card key. One entry per role — no collapsing.

#   Call 2 — PRICE: takes the structured work breakdown + rate card and
#             applies arithmetic to produce the commercial pricing table.
#             Structured input for the math step dramatically improves accuracy.

#   Special case — NO PRICING DATA:
#             If Call 1 returns {"no_pricing_data": true}, Call 2 is skipped
#             entirely and the route returns a clear signal so the UI can show
#             a meaningful message instead of a zeroed-out pricing card.

# Called by: POST /api/price/{rfp_id}
# """

# import json

# from langchain_openai import ChatOpenAI
# from langchain_core.prompts import ChatPromptTemplate

# from prompts.pricing_prompts import (
#     DECOMPOSE_SYSTEM_PROMPT, DECOMPOSE_USER_PROMPT,
#     PRICE_SYSTEM_PROMPT,    PRICE_USER_PROMPT,
# )
# from agents.rfp_analyser import parse_llm_json
# from utils.tokens import count_tokens


# # ── Sentinel returned when the RFP has no staffing requirements ───────────────
# NO_PRICING_DATA = object()


# async def run_pricing_estimator(
#     scorer_input: dict,
#     company_profile: dict,
#     llm: ChatOpenAI,
#     callbacks: list,
# ) -> tuple:
#     """
#     Run the 2-call Pricing Estimator agent.

#     Args:
#       scorer_input:    scorer_json from the analyser — verbatim resource
#                        requirements, contract period, scope details.
#       company_profile: company profile from DB — rate_card + pricing_config.
#       llm:             configured ChatOpenAI instance.
#       callbacks:       LangSmith tracer list.

#     Returns:
#       (pricing_dict, usage_dict)  — normal path
#       (NO_PRICING_DATA, usage_dict) — when RFP has no staffing requirements

#     pricing_dict contains:
#       no_pricing_data  — False on normal path
#       work_breakdown   — list of roles extracted from RFP
#       line_items       — priced line items (one per role)
#       summary          — totals with margin, contingency, GST
#       formatted        — human-readable INR amounts
#       pricing_notes    — rate card assumptions

#     Called by: POST /api/price/{rfp_id}
#     """
#     rate_card      = company_profile.get("rate_card", {})
#     pricing_config = company_profile.get("pricing_config", {
#         "margin_percent":      22,
#         "contingency_percent": 5,
#         "gst_percent":         18,
#         "currency":            "INR",
#     })

#     total_input  = 0
#     total_output = 0

#     # ── Call 1: Decompose RFP scope into per-role work breakdown ──────────────
#     # The LLM reads the scorer_input — which contains verbatim resource tables,
#     # staffing grids, and contract duration — and returns one entry per distinct
#     # role. If no staffing data is found it returns {"no_pricing_data": true}.

#     decompose_prompt = ChatPromptTemplate.from_messages([
#         ("system", DECOMPOSE_SYSTEM_PROMPT),
#         ("human",  DECOMPOSE_USER_PROMPT),
#     ])

#     decompose_response = await (decompose_prompt | llm).ainvoke(
#         {"scorer_input": json.dumps(scorer_input, indent=2)},
#         config={"callbacks": callbacks}
#     )

#     d_usage       = decompose_response.response_metadata.get("token_usage", {})
#     total_input  += d_usage.get("prompt_tokens",     count_tokens(str(scorer_input)))
#     total_output += d_usage.get("completion_tokens", count_tokens(decompose_response.content))

#     work_breakdown = parse_llm_json(decompose_response.content)

#     # ── Early exit: no staffing / pricing data in this RFP ───────────────────
#     if work_breakdown.get("no_pricing_data"):
#         reason = work_breakdown.get("reason", "No resource or staffing requirements found in this RFP.")
#         print(f"[PRICING] No pricing data — {reason}")
#         return NO_PRICING_DATA, {
#             "prompt_tokens":     total_input,
#             "completion_tokens": total_output,
#             "no_pricing_data":   True,
#             "reason":            reason,
#         }

#     roles_found = len(work_breakdown.get("work_breakdown", []))
#     print(
#         f"[PRICING] Call 1 done — {roles_found} role(s) extracted | "
#         f"{work_breakdown.get('total_resources', '?')} total resources | "
#         f"{work_breakdown.get('total_person_months', '?')} person-months"
#     )

#     # Log each extracted role for debugging
#     for entry in work_breakdown.get("work_breakdown", []):
#         print(
#             f"  → {entry.get('role_label', '?'):40s} "
#             f"x{entry.get('resource_count', '?'):>3} "
#             f"× {entry.get('months', '?'):>3} mo "
#             f"= {entry.get('person_months', '?'):>4} PM"
#         )

#     # ── Guard: empty work breakdown with no_pricing_data=false ───────────────
#     if not work_breakdown.get("work_breakdown"):
#         reason = "Work breakdown is empty — RFP may not contain explicit staffing requirements."
#         print(f"[PRICING] Empty breakdown — treating as no pricing data")
#         return NO_PRICING_DATA, {
#             "prompt_tokens":     total_input,
#             "completion_tokens": total_output,
#             "no_pricing_data":   True,
#             "reason":            reason,
#         }

#     # ── Call 2: Apply rate card and produce commercial pricing table ──────────
#     # The work breakdown now has one entry per role with role_key, count,
#     # and months. The LLM matches each role_key to the rate card and applies
#     # the margin / contingency / GST calculations.

#     price_prompt = ChatPromptTemplate.from_messages([
#         ("system", PRICE_SYSTEM_PROMPT),
#         ("human",  PRICE_USER_PROMPT),
#     ])

#     price_response = await (price_prompt | llm).ainvoke(
#         {
#             "work_breakdown": json.dumps(work_breakdown, indent=2),
#             "rate_card":      json.dumps(rate_card, indent=2),
#             "pricing_config": json.dumps(pricing_config, indent=2),
#         },
#         config={"callbacks": callbacks}
#     )

#     p_usage       = price_response.response_metadata.get("token_usage", {})
#     total_input  += p_usage.get("prompt_tokens",     count_tokens(str(work_breakdown)))
#     total_output += p_usage.get("completion_tokens", count_tokens(price_response.content))

#     pricing_table = parse_llm_json(price_response.content)

#     # ── Validate line item count matches work breakdown ───────────────────────
#     expected_lines = len(work_breakdown["work_breakdown"])
#     actual_lines   = len(pricing_table.get("line_items", []))
#     if actual_lines != expected_lines:
#         print(
#             f"[PRICING] WARNING: expected {expected_lines} line items, "
#             f"got {actual_lines}. Some roles may have been merged or dropped."
#         )

#     print(
#         f"[PRICING] Call 2 done — {actual_lines} line item(s) | "
#         f"Grand total: {pricing_table.get('formatted', {}).get('grand_total', '?')}"
#     )

#     # ── Combine both outputs ──────────────────────────────────────────────────
#     result = {
#         "no_pricing_data": False,
#         "work_breakdown":  work_breakdown.get("work_breakdown", []),
#         "line_items":      pricing_table.get("line_items", []),
#         "summary":         pricing_table.get("summary", {}),
#         "formatted":       pricing_table.get("formatted", {}),
#         "pricing_notes":   pricing_table.get("pricing_notes", ""),
#         "scope_notes":     work_breakdown.get("scope_notes", ""),
#     }

#     return result, {
#         "prompt_tokens":     total_input,
#         "completion_tokens": total_output,
#     }

"""
agents/pricing_estimator.py
============================
Pricing Estimator — 2-call agent.

Design:
  The analyser already extracts scorer_input.resource_requirements —
  a list of verbatim role strings from the RFP. The DECOMPOSE prompt
  reads that field directly as the primary source for role extraction.

  This eliminates the need for a separate PDF pre-processing step.
  The fix lives entirely in the prompts.

  Call 1 — DECOMPOSE:
    Reads scorer_input.resource_requirements (primary source).
    Supplements with any additional roles found in raw prose.
    Extracts billing duration from commercial_terms + strategic_notes.
    Returns one work_breakdown entry per distinct role.
    Returns {"no_pricing_data": true} only for goods/SaaS RFPs with
    genuinely zero staffing requirements.

  Call 2 — PRICE:
    Applies rate card to work_breakdown.
    role_count injected into prompt to enforce completeness.
    Returns full commercial pricing table with Indian INR formatting.

Called by: POST /api/price/{rfp_id}
"""

import json
import logging

from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate

from prompts.pricing_prompts import (
    DECOMPOSE_SYSTEM_PROMPT, DECOMPOSE_USER_PROMPT,
    PRICE_SYSTEM_PROMPT,    PRICE_USER_PROMPT,
)
from agents.rfp_analyser import parse_llm_json
from utils.tokens import count_tokens

logger = logging.getLogger(__name__)

# Sentinel returned when the RFP has no staffing requirements
NO_PRICING_DATA = object()


async def run_pricing_estimator(
    scorer_input:    dict,
    company_profile: dict,
    llm:             ChatOpenAI,
    callbacks:       list,
) -> tuple:
    """
    Run the 2-call Pricing Estimator agent.

    Args:
      scorer_input:    scorer_json from the analyser — contains
                       resource_requirements, commercial_terms,
                       strategic_notes, and all verbatim RFP data.
      company_profile: rate_card + pricing_config from DB.
      llm:             configured ChatOpenAI instance.
      callbacks:       LangSmith tracer list.

    Returns:
      (pricing_dict, usage_dict)    — normal path
      (NO_PRICING_DATA, usage_dict) — when RFP has no staffing requirements

    pricing_dict keys:
      no_pricing_data  — False on normal path
      work_breakdown   — list of per-role dicts extracted from RFP
      line_items       — priced line items (one per role)
      summary          — totals with margin, contingency, GST
      formatted        — human-readable INR amounts
      pricing_notes    — rate card assumptions
      scope_notes      — billing basis and key assumptions
    """
    rate_card      = company_profile.get("rate_card", {})
    pricing_config = company_profile.get("pricing_config", {
        "margin_percent":      22,
        "contingency_percent": 5,
        "gst_percent":         18,
        "currency":            "INR",
    })

    total_input  = 0
    total_output = 0

    # ── Log what resource_requirements contains ───────────────────────────────
    resource_reqs = scorer_input.get("resource_requirements", [])
    if resource_reqs:
        logger.info(
            f"[PRICING] scorer_input.resource_requirements has {len(resource_reqs)} entry/entries:"
        )
        for r in resource_reqs:
            logger.info(f"  • {r}")
    else:
        logger.warning(
            "[PRICING] scorer_input.resource_requirements is empty — "
            "DECOMPOSE will scan raw text. Check analyser output quality."
        )

    # ── Call 1: Decompose scorer_input into per-role work breakdown ───────────
    # The DECOMPOSE prompt reads resource_requirements as primary source.
    # Falls back to scanning all other fields if resource_requirements is empty.

    decompose_prompt = ChatPromptTemplate.from_messages([
        ("system", DECOMPOSE_SYSTEM_PROMPT),
        ("human",  DECOMPOSE_USER_PROMPT),
    ])

    decompose_response = await (decompose_prompt | llm).ainvoke(
        {"scorer_input": json.dumps(scorer_input, indent=2)},
        config={"callbacks": callbacks}
    )

    d_usage       = decompose_response.response_metadata.get("token_usage", {})
    total_input  += d_usage.get("prompt_tokens",     count_tokens(str(scorer_input)))
    total_output += d_usage.get("completion_tokens", count_tokens(decompose_response.content))

    work_breakdown = parse_llm_json(decompose_response.content)

    # ── Early exit: no staffing data in this RFP ──────────────────────────────
    if work_breakdown.get("no_pricing_data"):
        reason = work_breakdown.get("reason", "No resource or staffing requirements found.")
        logger.info(f"[PRICING] no_pricing_data — {reason}")
        return NO_PRICING_DATA, {
            "prompt_tokens":     total_input,
            "completion_tokens": total_output,
            "no_pricing_data":   True,
            "reason":            reason,
        }

    # ── Guard: empty work breakdown despite no_pricing_data=false ─────────────
    breakdown_entries = work_breakdown.get("work_breakdown", [])
    if not breakdown_entries:
        reason = (
            "Work breakdown is empty. The RFP may not contain explicit staffing requirements, "
            "or resource_requirements was not extracted by the analyser."
        )
        logger.warning(f"[PRICING] {reason}")
        return NO_PRICING_DATA, {
            "prompt_tokens":     total_input,
            "completion_tokens": total_output,
            "no_pricing_data":   True,
            "reason":            reason,
        }

    # ── Log extracted roles ───────────────────────────────────────────────────
    role_count = len(breakdown_entries)
    logger.info(
        f"[PRICING] Call 1 done — {role_count} role(s) | "
        f"{work_breakdown.get('total_resources', '?')} resources | "
        f"billing={work_breakdown.get('billing_months', '?')} months | "
        f"{work_breakdown.get('total_person_months', '?')} person-months"
    )
    for entry in breakdown_entries:
        logger.info(
            f"  → {entry.get('role_label', '?'):45s} "
            f"x{entry.get('resource_count', '?'):>3} "
            f"× {entry.get('months', '?'):>3} mo "
            f"= {entry.get('person_months', '?'):>5} PM"
        )

    # ── Warn if role count doesn't match resource_requirements ────────────────
    if resource_reqs and role_count != len(resource_reqs):
        logger.warning(
            f"[PRICING] role count mismatch: resource_requirements had {len(resource_reqs)} "
            f"entries but DECOMPOSE produced {role_count}. Some roles may be missing."
        )

    # ── Call 2: Apply rate card and build pricing table ───────────────────────
    # role_count is injected into the prompt so the LLM is explicitly told
    # how many line_items to produce — prevents silent role merging.

    price_prompt = ChatPromptTemplate.from_messages([
        ("system", PRICE_SYSTEM_PROMPT),
        ("human",  PRICE_USER_PROMPT),
    ])

    price_response = await (price_prompt | llm).ainvoke(
        {
            "work_breakdown": json.dumps(work_breakdown, indent=2),
            "rate_card":      json.dumps(rate_card, indent=2),
            "pricing_config": json.dumps(pricing_config, indent=2),
            "role_count":     str(role_count),
        },
        config={"callbacks": callbacks}
    )

    p_usage       = price_response.response_metadata.get("token_usage", {})
    total_input  += p_usage.get("prompt_tokens",     count_tokens(str(work_breakdown)))
    total_output += p_usage.get("completion_tokens", count_tokens(price_response.content))

    pricing_table = parse_llm_json(price_response.content)

    # ── Validate completeness ─────────────────────────────────────────────────
    actual_lines = len(pricing_table.get("line_items", []))
    if actual_lines != role_count:
        logger.warning(
            f"[PRICING] line_item count mismatch: expected {role_count}, got {actual_lines}. "
            "Some roles may have been merged or dropped by the LLM."
        )

    logger.info(
        f"[PRICING] Call 2 done — {actual_lines} line item(s) | "
        f"Grand total: {pricing_table.get('formatted', {}).get('grand_total', '?')}"
    )

    return {
        "no_pricing_data": False,
        "work_breakdown":  breakdown_entries,
        "line_items":      pricing_table.get("line_items", []),
        "summary":         pricing_table.get("summary", {}),
        "formatted":       pricing_table.get("formatted", {}),
        "pricing_notes":   pricing_table.get("pricing_notes", ""),
        "scope_notes":     work_breakdown.get("scope_notes", ""),
    }, {
        "prompt_tokens":     total_input,
        "completion_tokens": total_output,
    }