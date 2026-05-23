# """
# agents/proposal_generator.py
# ==============================
# Proposal Generator — 6-call sequential agent.

# Generates all 6 mandatory proposal sections by making one LLM call
# per section. Each call receives only the inputs relevant to that section —
# keeping each call focused and the output high quality.

# Sections:
#   1. Executive Summary         (Call 1)
#   2. Understanding of Req.     (Call 2)
#   3. Solution                  (Call 3)
#   4. Delivery Approach         (Call 4)
#   5. Other Value Adds          (Call 5)
#   6. Pricing                   (Call 6)

# Why sequential not parallel?
#   Each section can reference what was established in previous sections.
#   The delivery approach references the solution architecture.
#   The value adds reference the delivery model.
#   Sequential ensures coherence across the full document.

# Estimated cost: ~$0.01-0.015 per full proposal (~6000 output tokens total)
# Estimated time: ~25-35 seconds

# Called by: POST /api/proposal/{rfp_id}
# """

# import json

# from langchain_openai import ChatOpenAI
# from langchain_core.prompts import ChatPromptTemplate

# from prompts.proposal_prompts import (
#     EXEC_SUMMARY_SYSTEM,   EXEC_SUMMARY_USER,
#     UNDERSTANDING_SYSTEM,  UNDERSTANDING_USER,
#     SOLUTION_SYSTEM,       SOLUTION_USER,
#     DELIVERY_SYSTEM,       DELIVERY_USER,
#     VALUE_ADDS_SYSTEM,     VALUE_ADDS_USER,
#     PRICING_SYSTEM,        PRICING_USER,
# )
# from utils.tokens import count_tokens


# async def _call(system: str, user: str, inputs: dict,
#                 llm: ChatOpenAI, callbacks: list) -> tuple:
#     """Single LLM call helper. Returns (content, usage_dict)."""
#     prompt   = ChatPromptTemplate.from_messages([
#         ("system", system),
#         ("human",  user),
#     ])
#     response = await (prompt | llm).ainvoke(
#         inputs,
#         config={"callbacks": callbacks}
#     )
#     usage = response.response_metadata.get("token_usage", {})
#     return response.content.strip(), {
#         "prompt_tokens":     usage.get("prompt_tokens",     0),
#         "completion_tokens": usage.get("completion_tokens", 0),
#     }


# def _fmt_past_projects(kb_refs: list) -> str:
#     """Format approved KB references into readable text for prompts."""
#     if not kb_refs:
#         return "No specific past projects referenced."
#     lines = []
#     for i, ref in enumerate(kb_refs[:4], 1):
#         note = ref.get("human_note", "")
#         lines.append(
#             f"{i}. {ref.get('project_name', 'Unknown')} — "
#             f"{ref.get('client', '')} | {ref.get('sector', '')} | "
#             f"{ref.get('technologies', '')}"
#             + (f"\n   Note: {note}" if note else "")
#             + (f"\n   Relevance: {ref.get('why_relevant', '')}" if ref.get('why_relevant') else "")
#         )
#     return "\n".join(lines)


# def _fmt_pricing_table(approved_pricing: dict) -> str:
#     """Format approved pricing into readable text for the pricing prompt."""
#     if not approved_pricing:
#         return "Pricing not available."
#     line_items = approved_pricing.get("line_items", [])
#     summary    = approved_pricing.get("summary", {})
#     formatted  = approved_pricing.get("formatted", {})

#     rows = []
#     for item in line_items:
#         rows.append(
#             f"{item.get('role_label','')}: "
#             f"{item.get('resource_count','')} resources × "
#             f"{item.get('months','')} months × "
#             f"Rs.{item.get('rate_per_month_inr',0):,}/month = "
#             f"Rs.{item.get('base_cost_inr',0):,}"
#         )

#     summary_lines = [
#         f"Base Total:      Rs.{summary.get('total_base_cost_inr',0):,}",
#         f"Margin ({summary.get('margin_percent',0)}%): Rs.{summary.get('margin_amount_inr',0):,}",
#         f"Contingency ({summary.get('contingency_percent',0)}%): Rs.{summary.get('contingency_amount_inr',0):,}",
#         f"Pre-GST Total:   {formatted.get('pre_gst_total','?')}",
#         f"GST (18%):       Rs.{summary.get('gst_amount_inr',0):,}",
#         f"Grand Total:     {formatted.get('grand_total','?')} ({formatted.get('crore_value','?')})",
#         f"Monthly Rate:    {formatted.get('monthly_rate','?')}",
#     ]

#     return "\n".join(rows) + "\n\nSUMMARY:\n" + "\n".join(summary_lines)


# async def run_proposal_generator(
#     summary: dict,
#     scorer_input: dict,
#     kb_approvals: list,
#     pricing_approval: dict,
#     company_profile: dict,
#     llm: ChatOpenAI,
#     callbacks: list,
# ) -> tuple:
#     """
#     Run the 6-call Proposal Generator agent.

#     Args:
#       summary:          RFP summary JSON (from analyser)
#       scorer_input:     Verbatim RFP requirements (from analyser)
#       kb_approvals:     Approved KB reference list (from Gate 2)
#       pricing_approval: Approved pricing dict (from Gate 3)
#       company_profile:  Vendor profile from DB
#       llm:              ChatOpenAI instance
#       callbacks:        LangSmith tracer list

#     Returns: (proposal_dict, usage_dict)

#     proposal_dict contains:
#       sections — list of 6 dicts, each with section_number, title, content
#       metadata — call count, token usage, cost info
#     """
#     total_input  = 0
#     total_output = 0
#     sections     = []

#     # ── Prepare shared inputs ─────────────────────────────────────────────────
#     po          = summary.get("project_overview", {})
#     ct          = summary.get("commercial_terms", {})
#     sw          = summary.get("scope_of_work", {})
#     tech        = summary.get("technical_requirements", {})
#     win_themes  = summary.get("win_themes", [])
#     certs       = company_profile.get("certifications", [])

#     client_name   = po.get("issuing_organization", "the client")
#     contract_dur  = ct.get("contract_duration") or scorer_input.get("commercial_terms", {}).get("contract_period", "3 years")
#     payment_terms = ct.get("payment_terms") or scorer_input.get("commercial_terms", {}).get("payment_terms", "quarterly in arrears")
#     past_projects = _fmt_past_projects(kb_approvals)
#     pricing_text  = _fmt_pricing_table(pricing_approval)

#     resource_reqs = "\n".join(scorer_input.get("resource_requirements", [])) or \
#                     json.dumps(sw.get("deliverables", []))
#     deploy_locs   = ", ".join(scorer_input.get("deployment_locations", [])) or "Hyderabad (primary), Mumbai, Bangalore"
#     tech_reqs     = "\n".join(scorer_input.get("technical_requirements", [])) or \
#                     "\n".join(tech.get("mandatory", []))

#     # ── Call 1: Executive Summary ─────────────────────────────────────────────
#     print("[PROPOSAL] Call 1 — Executive Summary")
#     opportunity = (
#         f"Client: {client_name}\n"
#         f"Project: {po.get('title', 'Software Development Resource Empanelment')}\n"
#         f"Description: {po.get('brief_description', '')}\n"
#         f"Contract: {contract_dur}\n"
#         f"Budget: {ct.get('budget_range', 'Rate contract')}\n"
#         f"Scope: {po.get('scope_summary', json.dumps(sw.get('primary_objectives', [])))}"
#     )
#     vendor_profile = (
#         f"Company: {company_profile.get('company_name', 'NovaSpark Technologies Pvt. Ltd.')}\n"
#         f"Headcount: {company_profile.get('headcount', 120)}\n"
#         f"Founded: {company_profile.get('founded_year', 2015)}\n"
#         f"Certifications: {', '.join(certs[:5])}\n"
#         f"Core sectors: {', '.join(company_profile.get('core_sectors', ['BFSI'])[:3])}"
#     )
#     content1, u1 = await _call(
#         EXEC_SUMMARY_SYSTEM, EXEC_SUMMARY_USER,
#         {"opportunity": opportunity, "vendor_profile": vendor_profile,
#          "past_projects": past_projects},
#         llm, callbacks
#     )
#     total_input  += u1["prompt_tokens"]
#     total_output += u1["completion_tokens"]
#     sections.append({"section_number": 1, "title": "Executive Summary", "content": content1})
#     print(f"[PROPOSAL] Call 1 done — {u1['completion_tokens']} tokens")

#     # ── Call 2: Understanding of the Requirement ──────────────────────────────
#     print("[PROPOSAL] Call 2 — Understanding of the Requirement")
#     content2, u2 = await _call(
#         UNDERSTANDING_SYSTEM, UNDERSTANDING_USER,
#         {"scorer_input": json.dumps(scorer_input, indent=2)[:3000],
#          "summary":      json.dumps(summary, indent=2)[:2000]},
#         llm, callbacks
#     )
#     total_input  += u2["prompt_tokens"]
#     total_output += u2["completion_tokens"]
#     sections.append({"section_number": 2, "title": "Understanding of the Requirement", "content": content2})
#     print(f"[PROPOSAL] Call 2 done — {u2['completion_tokens']} tokens")

#     # ── Call 3: Solution ──────────────────────────────────────────────────────
#     print("[PROPOSAL] Call 3 — Solution")
#     vendor_caps = (
#         f"Certifications: {', '.join(certs)}\n"
#         f"Technologies: {', '.join(company_profile.get('core_technologies', [])[:15])}\n"
#         f"BFSI clients: {len(company_profile.get('bfsi_implementations', []))} past implementations"
#     )
#     content3, u3 = await _call(
#         SOLUTION_SYSTEM, SOLUTION_USER,
#         {"technical_requirements": tech_reqs,
#          "past_projects":          past_projects,
#          "vendor_capabilities":    vendor_caps},
#         llm, callbacks
#     )
#     total_input  += u3["prompt_tokens"]
#     total_output += u3["completion_tokens"]
#     sections.append({"section_number": 3, "title": "Solution", "content": content3})
#     print(f"[PROPOSAL] Call 3 done — {u3['completion_tokens']} tokens")

#     # ── Call 4: Delivery Approach ─────────────────────────────────────────────
#     print("[PROPOSAL] Call 4 — Delivery Approach")
#     vendor_team = (
#         f"Total headcount: {company_profile.get('headcount', 120)}\n"
#         f"Deployable within 6 weeks: {company_profile.get('deployable_resources_within_6_weeks', 45)}\n"
#         f"Certifications: {', '.join(certs[:6])}"
#     )
#     content4, u4 = await _call(
#         DELIVERY_SYSTEM, DELIVERY_USER,
#         {"resource_requirements": resource_reqs,
#          "deployment_locations":  deploy_locs,
#          "contract_period":       contract_dur,
#          "vendor_team":           vendor_team,
#          "past_projects":         past_projects},
#         llm, callbacks
#     )
#     total_input  += u4["prompt_tokens"]
#     total_output += u4["completion_tokens"]
#     sections.append({"section_number": 4, "title": "Delivery Approach", "content": content4})
#     print(f"[PROPOSAL] Call 4 done — {u4['completion_tokens']} tokens")

#     # ── Call 5: Other Value Adds ──────────────────────────────────────────────
#     print("[PROPOSAL] Call 5 — Other Value Adds")
#     client_context = (
#         f"Client: {client_name} — "
#         f"{summary.get('project_overview', {}).get('description', 'public sector bank')}"
#     )
#     vendor_strengths = (
#         f"Certifications: {', '.join(certs)}\n"
#         f"BFSI implementations: {', '.join([b.split('—')[0].strip() for b in company_profile.get('bfsi_implementations', [])[:4]])}\n"
#         f"Technologies: {', '.join(company_profile.get('core_technologies', [])[:10])}"
#     )
#     # Pull best outcomes from KB refs
#     past_outcomes = "\n".join([
#         f"- {ref.get('project_name','')}: {ref.get('why_relevant','')[:150]}"
#         for ref in kb_approvals[:3] if ref.get('why_relevant')
#     ]) or "Strong BFSI delivery track record."

#     content5, u5 = await _call(
#         VALUE_ADDS_SYSTEM, VALUE_ADDS_USER,
#         {"client_context":   client_context,
#          "vendor_strengths": vendor_strengths,
#          "past_outcomes":    past_outcomes,
#          "win_themes":       "\n".join(win_themes[:5])},
#         llm, callbacks
#     )
#     total_input  += u5["prompt_tokens"]
#     total_output += u5["completion_tokens"]
#     sections.append({"section_number": 5, "title": "Other Value Adds", "content": content5})
#     print(f"[PROPOSAL] Call 5 done — {u5['completion_tokens']} tokens")

#     # ── Call 6: Pricing ───────────────────────────────────────────────────────
#     print("[PROPOSAL] Call 6 — Pricing")
#     content6, u6 = await _call(
#         PRICING_SYSTEM, PRICING_USER,
#         {"approved_pricing": pricing_text,
#          "client_name":      client_name,
#          "contract_period":  contract_dur,
#          "payment_terms":    payment_terms},
#         llm, callbacks
#     )
#     total_input  += u6["prompt_tokens"]
#     total_output += u6["completion_tokens"]
#     sections.append({"section_number": 6, "title": "Pricing", "content": content6})
#     print(f"[PROPOSAL] Call 6 done — {u6['completion_tokens']} tokens")

#     print(f"[PROPOSAL] All 6 sections complete — "
#           f"total tokens: {total_input + total_output}")

#     return {"sections": sections}, {
#         "prompt_tokens":     total_input,
#         "completion_tokens": total_output,
#     }

"""
agents/proposal_generator.py
==============================
Proposal Generator — sequential agent.

Generates all proposal sections by making one LLM call per section.

CHANGES:
  1. Markdown stripping: _strip_markdown() cleans ## ** * ` from all
     section content after each LLM call, so even if the model ignores
     the formatting rules the output is always clean plain text.

  2. Dynamic RFP sections: if the RFP's submission_requirements lists
     mandatory proposal sections that are NOT covered by the standard 6
     (e.g. "Company Profile", "Compliance Matrix", "References"), the
     generator detects them and generates additional sections automatically.
     These are appended after the standard 6.

  3. required_sections passed to understanding + solution prompts so the
     LLM explicitly acknowledges the sections the RFP demands.

Why sequential not parallel?
  Each section can reference what was established in previous sections.
  Sequential ensures coherence across the full document.

Estimated cost: ~$0.01-0.018 per full proposal
Estimated time: ~25-40 seconds (more if dynamic sections added)
"""

import json
import re

from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate

from prompts.proposal_prompts import (
    EXEC_SUMMARY_SYSTEM,    EXEC_SUMMARY_USER,
    UNDERSTANDING_SYSTEM,   UNDERSTANDING_USER,
    SOLUTION_SYSTEM,        SOLUTION_USER,
    DELIVERY_SYSTEM,        DELIVERY_USER,
    VALUE_ADDS_SYSTEM,      VALUE_ADDS_USER,
    PRICING_SYSTEM,         PRICING_USER,
    DYNAMIC_SECTION_SYSTEM, DYNAMIC_SECTION_USER,
)
from utils.tokens import count_tokens


# ── Markdown stripper ─────────────────────────────────────────────────────────

def _strip_markdown(text: str) -> str:
    """
    Remove markdown syntax that LLMs sometimes emit despite instructions.

    Handles:
      ## Heading      →  HEADING  (converted to uppercase plain label)
      # Heading       →  HEADING
      **bold**        →  bold
      *italic*        →  italic
      __bold__        →  bold
      _italic_        →  italic
      `code`          →  code
      ```fences```    →  (removed entirely)
      ~~strikethrough~~  →  strikethrough
      [text](url)     →  text
      > blockquote    →  (> removed, text kept)

    Sub-section headings (##, ###) are converted to plain uppercase labels
    so the visual structure is preserved without markdown syntax.
    """
    if not text:
        return text

    # Remove code fences (``` ... ```) entirely — content inside is kept
    text = re.sub(r'```[a-z]*\n?', '', text)
    text = re.sub(r'```', '', text)

    # Convert ## headings to plain uppercase labels
    # e.g.  ## Solution Architecture  →  SOLUTION ARCHITECTURE
    def _heading_to_upper(m):
        label = m.group(2).strip()
        return label.upper()

    text = re.sub(r'^(#{1,6})\s+(.+)$', _heading_to_upper, text, flags=re.MULTILINE)

    # Remove bold/italic markers (order matters — do ** before *)
    text = re.sub(r'\*\*(.+?)\*\*', r'\1', text)
    text = re.sub(r'__(.+?)__',     r'\1', text)
    text = re.sub(r'\*(.+?)\*',     r'\1', text)
    text = re.sub(r'_(.+?)_',       r'\1', text)

    # Remove inline code
    text = re.sub(r'`(.+?)`', r'\1', text)

    # Remove strikethrough
    text = re.sub(r'~~(.+?)~~', r'\1', text)

    # Convert markdown links to plain text
    text = re.sub(r'\[(.+?)\]\(.+?\)', r'\1', text)

    # Remove blockquote markers
    text = re.sub(r'^>\s?', '', text, flags=re.MULTILINE)

    # Clean up any lines that are now just dashes or equals (setext headings)
    text = re.sub(r'^[-=]{3,}\s*$', '', text, flags=re.MULTILINE)

    # Collapse more than 2 consecutive blank lines
    text = re.sub(r'\n{3,}', '\n\n', text)

    return text.strip()


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _call(system: str, user: str, inputs: dict,
                llm: ChatOpenAI, callbacks: list) -> tuple:
    """Single LLM call. Returns (clean_content, usage_dict)."""
    prompt   = ChatPromptTemplate.from_messages([
        ("system", system),
        ("human",  user),
    ])
    response = await (prompt | llm).ainvoke(
        inputs,
        config={"callbacks": callbacks}
    )
    usage   = response.response_metadata.get("token_usage", {})
    content = _strip_markdown(response.content.strip())
    return content, {
        "prompt_tokens":     usage.get("prompt_tokens",     0),
        "completion_tokens": usage.get("completion_tokens", 0),
    }


def _fmt_past_projects(kb_refs: list) -> str:
    """Format approved KB references into readable text for prompts."""
    # Filter out the __kb_skipped__ sentinel if present
    real_refs = [r for r in kb_refs if not r.get("__kb_skipped__")]
    if not real_refs:
        return "No specific past projects referenced — this is a new domain engagement."
    lines = []
    for i, ref in enumerate(real_refs[:4], 1):
        note = ref.get("human_note", "")
        lines.append(
            f"{i}. {ref.get('project_name', 'Unknown')} — "
            f"{ref.get('client', '')} | {ref.get('sector', '')} | "
            f"{ref.get('technologies', '')}"
            + (f"\n   Note: {note}" if note else "")
            + (f"\n   Relevance: {ref.get('why_relevant', '')}" if ref.get('why_relevant') else "")
        )
    return "\n".join(lines)


def _fmt_pricing_table(approved_pricing: dict) -> str:
    """Format approved pricing into readable plain text for the pricing prompt."""
    if not approved_pricing:
        return "Pricing not available — add manually."
    line_items = approved_pricing.get("line_items", [])
    summary    = approved_pricing.get("summary", {})
    formatted  = approved_pricing.get("formatted", {})

    rows = []
    for item in line_items:
        rows.append(
            f"{item.get('role_label', '')}: "
            f"{item.get('resource_count', '')} resources x "
            f"{item.get('months', '')} months x "
            f"Rs.{item.get('rate_per_month_inr', 0):,}/month = "
            f"Rs.{item.get('base_cost_inr', 0):,}"
        )

    summary_lines = [
        f"Base Total:           Rs.{summary.get('total_base_cost_inr', 0):,}",
        f"Margin ({summary.get('margin_percent', 0)}%):       Rs.{summary.get('margin_amount_inr', 0):,}",
        f"Contingency ({summary.get('contingency_percent', 0)}%): Rs.{summary.get('contingency_amount_inr', 0):,}",
        f"Pre-GST Total:        {formatted.get('pre_gst_total', '?')}",
        f"GST (18%):            Rs.{summary.get('gst_amount_inr', 0):,}",
        f"Grand Total:          {formatted.get('grand_total', '?')} ({formatted.get('crore_value', '?')})",
        f"Monthly Rate:         {formatted.get('monthly_rate', '?')}",
    ]

    return "\n".join(rows) + "\n\nSUMMARY:\n" + "\n".join(summary_lines)


# ── Standard section titles (used for dedup against dynamic sections) ─────────

STANDARD_SECTION_TITLES = {
    "executive summary",
    "understanding of the requirement",
    "understanding of requirement",
    "solution",
    "delivery approach",
    "other value adds",
    "value adds",
    "pricing",
    "commercials",
}

def _is_standard_section(name: str) -> bool:
    """Return True if this section name is already covered by the standard 6."""
    normalised = name.lower().strip()
    for std in STANDARD_SECTION_TITLES:
        if std in normalised or normalised in std:
            return True
    return False


def _get_dynamic_sections(summary: dict) -> list:
    """
    Extract RFP-mandated proposal sections that are NOT in the standard 6.

    Reads from summary.submission_requirements.required_sections.
    Returns a list of section name strings.

    Example RFP required_sections:
      ["Executive Summary", "Company Profile", "Technical Approach",
       "Compliance Matrix", "Past Experience", "Financial Bid"]
    
    Of these, "Company Profile", "Compliance Matrix", and "Past Experience"
    would be returned as dynamic sections (the others map to standard sections).
    """
    sr = summary.get("submission_requirements", {})
    required = sr.get("required_sections", [])

    if not required:
        return []

    dynamic = []
    for section in required:
        if isinstance(section, str) and not _is_standard_section(section):
            dynamic.append(section.strip())

    return dynamic


# ── Main generator ────────────────────────────────────────────────────────────

async def run_proposal_generator(
    summary: dict,
    scorer_input: dict,
    kb_approvals: list,
    pricing_approval: dict,
    company_profile: dict,
    llm: ChatOpenAI,
    callbacks: list,
) -> tuple:
    """
    Run the Proposal Generator agent.

    Generates standard 6 sections + any dynamic sections required by the RFP.
    All output is markdown-stripped before storage.

    Returns: (proposal_dict, usage_dict)
    """
    total_input  = 0
    total_output = 0
    sections     = []

    # ── Prepare shared inputs ─────────────────────────────────────────────────
    po            = summary.get("project_overview", {})
    ct            = summary.get("commercial_terms", {})
    sw            = summary.get("scope_of_work", {})
    tech          = summary.get("technical_requirements", {})
    win_themes    = summary.get("win_themes", [])
    certs         = company_profile.get("certifications", [])
    sr            = summary.get("submission_requirements", {})

    client_name   = po.get("issuing_organization", "the client")
    contract_dur  = (ct.get("contract_duration")
                     or scorer_input.get("commercial_terms", {}).get("contract_period", "3 years"))
    payment_terms = (ct.get("payment_terms")
                     or scorer_input.get("commercial_terms", {}).get("payment_terms", "quarterly in arrears"))
    past_projects = _fmt_past_projects(kb_approvals)
    pricing_text  = _fmt_pricing_table(pricing_approval)

    resource_reqs = ("\n".join(scorer_input.get("resource_requirements", []))
                     or json.dumps(sw.get("deliverables", [])))
    deploy_locs   = (", ".join(scorer_input.get("deployment_locations", []))
                     or "Primary office of the client")
    tech_reqs     = ("\n".join(scorer_input.get("technical_requirements", []))
                     or "\n".join(tech.get("mandatory", [])))

    # Format required sections as a readable list for prompts
    required_sections_text = (
        "\n".join(f"- {s}" for s in sr.get("required_sections", []))
        or "Standard proposal sections apply."
    )

    # ── Call 1: Executive Summary ─────────────────────────────────────────────
    print("[PROPOSAL] Call 1 — Executive Summary")
    opportunity = (
        f"Client: {client_name}\n"
        f"Project: {po.get('title', '')}\n"
        f"Description: {po.get('brief_description', '')}\n"
        f"Contract: {contract_dur}\n"
        f"Budget: {ct.get('budget_range', 'Rate contract')}\n"
        f"Scope: {json.dumps(sw.get('primary_objectives', []))}"
    )
    vendor_profile_text = (
        f"Company: {company_profile.get('company_name', '')}\n"
        f"Headcount: {company_profile.get('headcount', 120)}\n"
        f"Founded: {company_profile.get('founded_year', 2015)}\n"
        f"Certifications: {', '.join(certs[:5])}\n"
        f"Core sectors: {', '.join(company_profile.get('core_sectors', ['BFSI'])[:3])}"
    )
    content1, u1 = await _call(
        EXEC_SUMMARY_SYSTEM, EXEC_SUMMARY_USER,
        {
            "opportunity":    opportunity,
            "vendor_profile": vendor_profile_text,
            "past_projects":  past_projects,
        },
        llm, callbacks,
    )
    total_input  += u1["prompt_tokens"]
    total_output += u1["completion_tokens"]
    sections.append({"section_number": 1, "title": "Executive Summary", "content": content1})
    print(f"[PROPOSAL] Call 1 done — {u1['completion_tokens']} tokens")

    # ── Call 2: Understanding of the Requirement ──────────────────────────────
    print("[PROPOSAL] Call 2 — Understanding of the Requirement")
    content2, u2 = await _call(
        UNDERSTANDING_SYSTEM, UNDERSTANDING_USER,
        {
            "scorer_input":      json.dumps(scorer_input, indent=2)[:3000],
            "summary":           json.dumps(summary, indent=2)[:2000],
            "required_sections": required_sections_text,
        },
        llm, callbacks,
    )
    total_input  += u2["prompt_tokens"]
    total_output += u2["completion_tokens"]
    sections.append({"section_number": 2, "title": "Understanding of the Requirement", "content": content2})
    print(f"[PROPOSAL] Call 2 done — {u2['completion_tokens']} tokens")

    # ── Call 3: Solution ──────────────────────────────────────────────────────
    print("[PROPOSAL] Call 3 — Solution")
    vendor_caps = (
        f"Certifications: {', '.join(certs)}\n"
        f"Technologies: {', '.join(company_profile.get('core_technologies', [])[:15])}\n"
        f"BFSI clients: {len(company_profile.get('bfsi_implementations', []))} past implementations"
    )
    content3, u3 = await _call(
        SOLUTION_SYSTEM, SOLUTION_USER,
        {
            "technical_requirements": tech_reqs,
            "past_projects":          past_projects,
            "vendor_capabilities":    vendor_caps,
            "required_sections":      required_sections_text,
        },
        llm, callbacks,
    )
    total_input  += u3["prompt_tokens"]
    total_output += u3["completion_tokens"]
    sections.append({"section_number": 3, "title": "Solution", "content": content3})
    print(f"[PROPOSAL] Call 3 done — {u3['completion_tokens']} tokens")

    # ── Call 4: Delivery Approach ─────────────────────────────────────────────
    print("[PROPOSAL] Call 4 — Delivery Approach")
    vendor_team = (
        f"Total headcount: {company_profile.get('headcount', 120)}\n"
        f"Deployable within 6 weeks: {company_profile.get('deployable_resources_within_6_weeks', 45)}\n"
        f"Certifications: {', '.join(certs[:6])}"
    )
    content4, u4 = await _call(
        DELIVERY_SYSTEM, DELIVERY_USER,
        {
            "resource_requirements": resource_reqs,
            "deployment_locations":  deploy_locs,
            "contract_period":       contract_dur,
            "vendor_team":           vendor_team,
            "past_projects":         past_projects,
        },
        llm, callbacks,
    )
    total_input  += u4["prompt_tokens"]
    total_output += u4["completion_tokens"]
    sections.append({"section_number": 4, "title": "Delivery Approach", "content": content4})
    print(f"[PROPOSAL] Call 4 done — {u4['completion_tokens']} tokens")

    # ── Call 5: Other Value Adds ──────────────────────────────────────────────
    print("[PROPOSAL] Call 5 — Other Value Adds")
    client_context = (
        f"Client: {client_name} — "
        f"{po.get('description', 'public sector bank / government organisation')}"
    )
    vendor_strengths = (
        f"Certifications: {', '.join(certs)}\n"
        f"BFSI implementations: "
        f"{', '.join([b.split('—')[0].strip() for b in company_profile.get('bfsi_implementations', [])[:4]])}\n"
        f"Technologies: {', '.join(company_profile.get('core_technologies', [])[:10])}"
    )
    real_refs    = [r for r in kb_approvals if not r.get("__kb_skipped__")]
    past_outcomes = "\n".join([
        f"- {ref.get('project_name', '')}: {ref.get('why_relevant', '')[:150]}"
        for ref in real_refs[:3] if ref.get('why_relevant')
    ]) or "Strong BFSI delivery track record with documented outcomes."

    content5, u5 = await _call(
        VALUE_ADDS_SYSTEM, VALUE_ADDS_USER,
        {
            "client_context":   client_context,
            "vendor_strengths": vendor_strengths,
            "past_outcomes":    past_outcomes,
            "win_themes":       "\n".join(win_themes[:5]),
        },
        llm, callbacks,
    )
    total_input  += u5["prompt_tokens"]
    total_output += u5["completion_tokens"]
    sections.append({"section_number": 5, "title": "Other Value Adds", "content": content5})
    print(f"[PROPOSAL] Call 5 done — {u5['completion_tokens']} tokens")

    # ── Call 6: Pricing ───────────────────────────────────────────────────────
    print("[PROPOSAL] Call 6 — Pricing")
    content6, u6 = await _call(
        PRICING_SYSTEM, PRICING_USER,
        {
            "approved_pricing": pricing_text,
            "client_name":      client_name,
            "contract_period":  contract_dur,
            "payment_terms":    payment_terms,
        },
        llm, callbacks,
    )
    total_input  += u6["prompt_tokens"]
    total_output += u6["completion_tokens"]
    sections.append({"section_number": 6, "title": "Pricing", "content": content6})
    print(f"[PROPOSAL] Call 6 done — {u6['completion_tokens']} tokens")

    # ── Dynamic RFP-specific sections ─────────────────────────────────────────
    dynamic_sections = _get_dynamic_sections(summary)
    if dynamic_sections:
        print(f"[PROPOSAL] {len(dynamic_sections)} dynamic section(s) detected from RFP: {dynamic_sections}")

    rfp_summary_short = json.dumps(summary, indent=2)[:2000]

    for i, section_name in enumerate(dynamic_sections):
        sec_num = 7 + i
        print(f"[PROPOSAL] Dynamic call {sec_num} — {section_name}")

        content_d, ud = await _call(
            DYNAMIC_SECTION_SYSTEM, DYNAMIC_SECTION_USER,
            {
                "section_name":   section_name,
                "client_context": client_context,
                "vendor_profile": vendor_profile_text,
                "past_projects":  past_projects,
                "rfp_summary":    rfp_summary_short,
            },
            llm, callbacks,
        )
        total_input  += ud["prompt_tokens"]
        total_output += ud["completion_tokens"]
        sections.append({
            "section_number": sec_num,
            "title":          section_name,
            "content":        content_d,
            "dynamic":        True,   # flag so frontend can show it differently if needed
        })
        print(f"[PROPOSAL] Dynamic call {sec_num} done — {ud['completion_tokens']} tokens")

    total_calls = 6 + len(dynamic_sections)
    print(
        f"[PROPOSAL] Complete — {total_calls} calls | "
        f"sections: {len(sections)} | "
        f"tokens: {total_input + total_output}"
    )

    return {"sections": sections}, {
        "prompt_tokens":     total_input,
        "completion_tokens": total_output,
    }