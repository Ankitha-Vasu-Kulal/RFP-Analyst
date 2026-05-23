"""
functions/clarification_generator.py
======================================
Clarification Question Generator — rule-based, zero LLM cost.

Responsibility:
  Scans the RFP summary JSON for missing or empty fields.
  For each gap found, returns a predefined question the vendor
  should ask the issuer before writing the proposal.

Why rule-based and not LLM?
  - Zero cost — runs on every RFP with no API call
  - Deterministic — same summary always produces same questions
  - Fast — instant, no network call needed
  - Predictable — questions are reviewed and approved upfront

Each question carries:
  field            — which summary field is missing
  question         — what to ask the issuer
  why_important    — why this matters for the bid
  proposal_section — which proposal section needs this info
  priority         — HIGH / MEDIUM / LOW

Called by: GET /api/clarify/{rfp_id}
"""

from typing import List, Dict


# ── Question Bank ─────────────────────────────────────────────────────────────
# One entry per summary field that could be missing.
# Keys match the dot-notation path in the summary JSON.
# proposal_section maps to the 6 mandatory proposal sections:
#   Executive Summary | Understanding of the Requirement |
#   Solution | Delivery Approach | Other Value Adds | Pricing

QUESTION_BANK: List[Dict] = [

    # ── Project Overview ──────────────────────────────────────────────────────
    {
        "field":            "project_overview.title",
        "question":         "What is the official title of this project or engagement?",
        "why_important":    "The proposal title page and executive summary must use the exact official project name.",
        "proposal_section": "Executive Summary",
        "priority":         "MEDIUM",
    },
    {
        "field":            "project_overview.issuing_organization",
        "question":         "Which department or business unit within your organisation is issuing this RFP?",
        "why_important":    "The proposal must be addressed to the correct department and authorised signatory.",
        "proposal_section": "Executive Summary",
        "priority":         "MEDIUM",
    },
    {
        "field":            "project_overview.brief_description",
        "question":         "Can you provide a brief description of the overall project objective and expected outcome?",
        "why_important":    "Required to write the executive summary and demonstrate understanding of the requirement.",
        "proposal_section": "Executive Summary",
        "priority":         "HIGH",
    },
    {
        "field":            "project_overview.project_type",
        "question":         "Is this engagement a fixed-price project, a rate contract (man-month basis), or a time-and-material engagement?",
        "why_important":    "The contract type determines how the pricing section is structured.",
        "proposal_section": "Pricing",
        "priority":         "HIGH",
    },

    # ── Key Dates ─────────────────────────────────────────────────────────────
    {
        "field":            "key_dates",
        "question":         "What are the key milestone dates — bid submission deadline, technical bid opening, commercial bid opening, and expected contract award date?",
        "why_important":    "Required for the delivery timeline and project plan in the proposal.",
        "proposal_section": "Delivery Approach",
        "priority":         "HIGH",
    },

    # ── Scope of Work ─────────────────────────────────────────────────────────
    {
        "field":            "scope_of_work.primary_objectives",
        "question":         "What are the primary objectives the selected vendor is expected to achieve during this engagement?",
        "why_important":    "Required to write the Understanding of the Requirement section accurately.",
        "proposal_section": "Understanding of the Requirement",
        "priority":         "HIGH",
    },
    {
        "field":            "scope_of_work.deliverables",
        "question":         "What are the specific deliverables expected from the vendor — documents, source code, reports, trained resources?",
        "why_important":    "Deliverables define the scope boundary and are referenced throughout the proposal.",
        "proposal_section": "Understanding of the Requirement",
        "priority":         "HIGH",
    },

    # ── Technical Requirements ────────────────────────────────────────────────
    {
        "field":            "technical_requirements.mandatory",
        "question":         "What are the mandatory technical requirements that the vendor's solution or resources must meet?",
        "why_important":    "Mandatory requirements must be addressed point-by-point in the Solution section.",
        "proposal_section": "Understanding of the Requirement",
        "priority":         "HIGH",
    },
    {
        "field":            "technical_requirements.technology_stack",
        "question":         "What is the current technology stack in use at your organisation — languages, frameworks, platforms, databases, and API gateways?",
        "why_important":    "Required to design the Solution Architecture and propose the right resource profiles.",
        "proposal_section": "Solution",
        "priority":         "HIGH",
    },

    # ── Vendor Qualifications ─────────────────────────────────────────────────
    {
        "field":            "vendor_qualifications.mandatory_criteria",
        "question":         "What are the mandatory eligibility criteria a vendor must satisfy to be considered for this bid?",
        "why_important":    "Vendor must confirm compliance with each mandatory criterion in the proposal.",
        "proposal_section": "Understanding of the Requirement",
        "priority":         "HIGH",
    },
    {
        "field":            "vendor_qualifications.certifications_required",
        "question":         "Are there specific certifications or accreditations required from the vendor — such as CMMI level, ISO certifications, or technology partnerships?",
        "why_important":    "Certifications must be listed and proof attached in the qualifications section of the proposal.",
        "proposal_section": "Understanding of the Requirement",
        "priority":         "HIGH",
    },

    # ── Evaluation Criteria ───────────────────────────────────────────────────
    {
        "field":            "evaluation_criteria",
        "question":         "How will proposals be evaluated — what are the technical and commercial evaluation criteria and their respective weightages?",
        "why_important":    "The proposal must be structured to score maximum marks on the evaluation criteria.",
        "proposal_section": "Understanding of the Requirement",
        "priority":         "HIGH",
    },

    # ── Commercial Terms ──────────────────────────────────────────────────────
    {
        "field":            "commercial_terms.budget_range",
        "question":         "What is the approved budget or expected rate range for this engagement?",
        "why_important":    "Required to prepare competitive and realistic pricing in the Pricing section.",
        "proposal_section": "Pricing",
        "priority":         "HIGH",
    },
    {
        "field":            "commercial_terms.contract_type",
        "question":         "Will this be a fixed-price contract, a rate card contract, or a time-and-material engagement?",
        "why_important":    "Determines the pricing model and commercial bid format.",
        "proposal_section": "Pricing",
        "priority":         "HIGH",
    },
    {
        "field":            "commercial_terms.payment_terms",
        "question":         "What are the payment terms — advance payment, milestone-based payments, or quarterly arrears?",
        "why_important":    "Affects cashflow planning and is referenced in the commercial proposal.",
        "proposal_section": "Pricing",
        "priority":         "HIGH",
    },
    {
        "field":            "commercial_terms.contract_duration",
        "question":         "What is the initial contract period and are there provisions for extension?",
        "why_important":    "Contract duration determines resource planning and total cost of engagement.",
        "proposal_section": "Executive Summary",
        "priority":         "HIGH",
    },

    # ── Submission Requirements ───────────────────────────────────────────────
    {
        "field":            "submission_requirements.format",
        "question":         "What format should proposals be submitted in — PDF, Word document, or online portal form?",
        "why_important":    "Proposal must be prepared and submitted in the exact format specified.",
        "proposal_section": "Delivery Approach",
        "priority":         "MEDIUM",
    },
    {
        "field":            "submission_requirements.page_limit",
        "question":         "Is there a page limit for the technical proposal or any specific section?",
        "why_important":    "Determines the level of detail that can be included in each proposal section.",
        "proposal_section": "Delivery Approach",
        "priority":         "LOW",
    },
    {
        "field":            "submission_requirements.submission_method",
        "question":         "What is the submission method — online portal, email, or physical submission? If portal, what is the URL?",
        "why_important":    "Required to ensure the bid is submitted through the correct channel before the deadline.",
        "proposal_section": "Delivery Approach",
        "priority":         "MEDIUM",
    },

    # ── Win Themes ────────────────────────────────────────────────────────────
    {
        "field":            "win_themes",
        "question":         "What key differentiators or vendor strengths are most important to your organisation for this engagement?",
        "why_important":    "Win themes shape the narrative of the proposal and the Other Value Adds section.",
        "proposal_section": "Other Value Adds",
        "priority":         "MEDIUM",
    },

    # ── Red Flags ─────────────────────────────────────────────────────────────
    {
        "field":            "red_flags_risks",
        "question":         "Are there any specific risks, constraints, or challenges vendors should be aware of before submitting a proposal?",
        "why_important":    "Risk awareness shapes the Solution approach and delivery methodology.",
        "proposal_section": "Solution",
        "priority":         "MEDIUM",
    },

    # ── Proposal-Section Specific (fields present but sections still need info) ──
    {
        "field":            "deployment_locations",
        "question":         "Where exactly must resources be deployed — specific city, office, or data centre locations?",
        "why_important":    "Resource deployment locations affect logistics, travel costs, and the delivery plan.",
        "proposal_section": "Delivery Approach",
        "priority":         "HIGH",
    },
    {
        "field":            "onsite_offshore_split",
        "question":         "What is the expected onsite versus offshore split for this engagement?",
        "why_important":    "Determines the delivery model described in the Delivery Approach section.",
        "proposal_section": "Delivery Approach",
        "priority":         "MEDIUM",
    },
    {
        "field":            "governance_frequency",
        "question":         "How often are governance reviews and progress reports expected — daily, weekly, or monthly?",
        "why_important":    "Governance structure and reporting cadence must be described in the Delivery Approach.",
        "proposal_section": "Delivery Approach",
        "priority":         "MEDIUM",
    },
    {
        "field":            "existing_integrations",
        "question":         "What existing systems, platforms, or third-party services will the vendor's solution need to integrate with?",
        "why_important":    "Integration requirements directly shape the Solution Architecture.",
        "proposal_section": "Solution",
        "priority":         "HIGH",
    },
    {
        "field":            "subcontracting_policy",
        "question":         "Is subcontracting allowed for any roles, and if so, what are the conditions and approval process?",
        "why_important":    "Affects how the delivery team is composed in the Delivery Approach section.",
        "proposal_section": "Delivery Approach",
        "priority":         "MEDIUM",
    },
]


# ── Gap Detection Helpers ─────────────────────────────────────────────────────

def _is_missing(value) -> bool:
    """
    Returns True if a summary field value is considered missing/empty.
    Handles all the ways the LLM signals missing information.
    """
    if value is None:
        return True
    if isinstance(value, str):
        v = value.strip().lower()
        return v in ("", "not specified", "not available", "n/a",
                     "none", "unknown", "tbd", "to be determined")
    if isinstance(value, list):
        return len(value) == 0
    if isinstance(value, dict):
        return all(_is_missing(v) for v in value.values())
    return False


def _get_nested(d: dict, path: str):
    """
    Get a value from a nested dict using dot notation.
    e.g. _get_nested(summary, "commercial_terms.budget_range")
    Returns None if any key in the path is missing.
    """
    keys = path.split(".")
    current = d
    for key in keys:
        if not isinstance(current, dict) or key not in current:
            return None
        current = current[key]
    return current


# ── Proposal-Section Specific Gap Detection ───────────────────────────────────
# These gaps are not directly in the summary JSON fields but are inferred
# from what proposal sections need that the summary doesn't cover.

PROPOSAL_SECTION_CHECKS = {
    "deployment_locations": lambda s: (
        _is_missing(_get_nested(s, "submission_requirements.submission_method")) or
        not any("location" in str(v).lower() or "deploy" in str(v).lower()
                for v in (_get_nested(s, "scope_of_work.deliverables") or []))
    ),
    "onsite_offshore_split": lambda s: (
        not any("onsite" in str(v).lower() or "offshore" in str(v).lower()
                for v in (_get_nested(s, "scope_of_work.primary_objectives") or []) +
                          (_get_nested(s, "scope_of_work.deliverables") or []))
    ),
    "governance_frequency": lambda s: (
        not any("governance" in str(v).lower() or "report" in str(v).lower() or "review" in str(v).lower()
                for v in (_get_nested(s, "scope_of_work.deliverables") or []))
    ),
    "existing_integrations": lambda s: (
        _is_missing(_get_nested(s, "technical_requirements.technology_stack"))
    ),
    "subcontracting_policy": lambda s: (
        not any("subcontract" in str(v).lower()
                for v in (_get_nested(s, "vendor_qualifications.mandatory_criteria") or []))
    ),
}


# ── Main Generator Function ───────────────────────────────────────────────────

def generate_clarification_questions(summary: dict) -> List[Dict]:
    """
    Scan the summary JSON for missing fields and return a list of
    clarification questions the vendor should ask the issuer.

    Args:
      summary: the summary_json dict from the analyser

    Returns: list of question dicts, each with:
      field, question, why_important, proposal_section, priority

    Called by: GET /api/clarify/{rfp_id}
    """
    # Fields to check directly in the question bank
    DIRECT_FIELDS = {q["field"] for q in QUESTION_BANK
                     if "." in q["field"] or q["field"] in (
                         "key_dates", "evaluation_criteria",
                         "win_themes", "red_flags_risks"
                     )}

    gaps_found = set()
    questions  = []

    for q in QUESTION_BANK:
        field = q["field"]

        # Proposal-section specific checks
        if field in PROPOSAL_SECTION_CHECKS:
            if PROPOSAL_SECTION_CHECKS[field](summary):
                gaps_found.add(field)
                questions.append({k: v for k, v in q.items()})
            continue

        # Direct field check — dot notation
        value = _get_nested(summary, field)

        # Top-level list fields
        if "." not in field:
            value = summary.get(field)

        if _is_missing(value):
            gaps_found.add(field)
            questions.append({k: v for k, v in q.items()})

    print(f"[CLARIFY] Found {len(questions)} gaps in summary")
    return questions