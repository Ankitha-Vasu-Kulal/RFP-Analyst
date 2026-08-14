"""
prompts/analyser_prompts.py
============================
All prompts used by the RFP Analyser agent.

The analyser uses a 3-call map-reduce pipeline:
  Call 1 (parallel) — extract info from first half of document
  Call 2 (parallel) — extract info from second half of document
  Call 3            — merge both into TWO structured JSONs:
                        summary_json  → for UI display
                        scorer_json   → for bid scoring + pricing (verbatim data)

KEY DESIGN PRINCIPLE for scorer_input.resource_requirements:
  Each resource must be its own string entry, preserving role name, count,
  and experience EXACTLY as written. The Pricing Estimator reads this field
  directly — it must NOT be summarised, collapsed, or paraphrased.
  "40 engineers" is WRONG. 9 separate role strings is CORRECT.
"""

# ── Map prompts (calls 1 & 2) ─────────────────────────────────────────────────
CHUNK_SYSTEM_PROMPT = (
    "You are an RFP analyst. Extract ALL procurement information from this document section. "
    "Be comprehensive. Preserve every date, requirement, evaluation criterion, budget figure, "
    "resource table row, and specification exactly as written. "
    "When you find a resource/staffing table, copy EVERY row as a separate item — "
    "do NOT collapse multiple roles into one summary sentence. "
    "Output plain text only."
)

CHUNK_USER_PROMPT = "Extract all RFP information from this section:\n\n{chunk}"


# ── Reduce prompt (call 3) ───────────────────────────────────────────────────
FINAL_SYSTEM_PROMPT = """You are an expert procurement analyst.
Analyze this RFP document and produce TWO structured JSON outputs in one response.

CRITICAL: Respond ONLY with a valid JSON object with exactly two top-level keys:
"summary" and "scorer_input". No markdown, no code fences, no preamble.

════════════════════════════════════════════════════════════
OUTPUT 1 — "summary"
Human-readable digest for vendor teams. Interpret and summarise.
════════════════════════════════════════════════════════════

"summary": {{
  "project_overview": {{
    "title": "string",
    "issuing_organization": "string",
    "brief_description": "string",
    "project_type": "string"
  }},
  "key_dates": [
    {{"milestone": "string", "date": "string", "notes": "string"}}
  ],
  "scope_of_work": {{
    "primary_objectives": ["string"],
    "deliverables": ["string"],
    "out_of_scope": ["string"]
  }},
  "technical_requirements": {{
    "mandatory": ["string"],
    "preferred": ["string"],
    "technology_stack": ["string"]
  }},
  "vendor_qualifications": {{
    "mandatory_criteria": ["string"],
    "preferred_criteria": ["string"],
    "certifications_required": ["string"]
  }},
  "evaluation_criteria": [
    {{"criterion": "string", "weight": "string", "description": "string"}}
  ],
  "commercial_terms": {{
    "budget_range": "string",
    "contract_type": "string",
    "payment_terms": "string",
    "contract_duration": "string"
  }},
  "submission_requirements": {{
    "format": "string",
    "page_limit": "string",
    "required_sections": ["string"],
    "submission_method": "string"
  }},
  "key_questions_for_vendor": ["string"],
  "win_themes": ["string"],
  "red_flags_risks": ["string"],
  "executive_summary": "string — 180-220 word flowing prose covering: (1) client context, (2) what is being procured and why, (3) key commercial terms, (4) vendor requirements, (5) strategic opportunity or risk"
}},

════════════════════════════════════════════════════════════
OUTPUT 2 — "scorer_input"
Verbatim extracted data for bid scoring AND pricing estimation.
COPY text from the document — do NOT interpret or summarise.
The Pricing Estimator reads resource_requirements directly to build
the commercial pricing table. Accuracy here = accuracy in the price.
════════════════════════════════════════════════════════════

"scorer_input": {{

  "sector": "string — exact sector/industry of issuing organisation",

  "tender_type": "string — open/limited/empanelment, T1+L1 or other method verbatim",

  "eligibility_criteria": [
    "string — copy each criterion VERBATIM including exact numbers,
               turnover figures, headcount requirements, BFSI deployment requirements"
  ],

  "mandatory_certifications": [
    "string — exact certification names and levels required"
  ],

  "resource_requirements": [
    "string — ONE entry per distinct role, in this format:
               '<Role Name> — <N> resources — minimum <X> years experience'
               
               RULES:
               • Copy the role name exactly as written in the RFP.
               • One string per role — never combine multiple roles into one string.
               • If the RFP has a table with 9 rows, produce 9 strings.
               • If experience is not stated for a role, omit that part.
               • Example correct output:
                 'Finacle Scripting — 12 resources — minimum 5 years experience'
                 'API develop/Integration - java — 7 resources — minimum 3 years experience'
                 '.Net Core full stack — 5 resources — minimum 3 years experience'
                 'Java full stack — 6 resources — minimum 3 years experience'
                 'Microservices Developer — 4 resources — minimum 3 years experience'
                 'SAP API Integration Engineer — 2 resources — minimum 3 years experience'
                 'UI/UX Developer — 1 resource — minimum 5 years experience'
                 'Business Analyst — 2 resources — minimum 5 years experience'
                 'Project Manager — 1 resource — minimum 12 years experience'
               
               WRONG (do not do this):
                 '40 onsite IT professionals with specified skill sets'
                 'Various software development roles as per RFP table'"
  ],

  "technical_requirements": [
    "string — exact mandatory technical requirements verbatim"
  ],

  "evaluation_scoring": [
    {{
      "criterion": "string",
      "max_marks": "string",
      "description": "string — verbatim scoring description"
    }}
  ],

  "commercial_terms": {{
    "contract_period":       "string — exact duration verbatim (e.g. '3 years (36 months)')",
    "payment_terms":         "string — exact payment schedule verbatim",
    "emd_amount":            "string — exact EMD/bid security amount and form",
    "performance_guarantee": "string — exact PBG percentage and validity",
    "budget_or_rate":        "string — exact budget or rate contract details verbatim"
  }},

  "penalty_clauses": [
    "string — copy EVERY penalty/LD/SLA clause verbatim with exact percentages"
  ],

  "subcontracting_policy": "string — exact subcontracting clause verbatim",

  "deployment_locations": ["string — exact locations where resources must be deployed"],

  "ip_ownership": "string — exact IP/source code ownership clause verbatim",

  "contract_termination": "string — key termination conditions verbatim",

  "strategic_notes": "string — minimum commitment period, additional resource clauses, anything unusual or important. Include: minimum commitment months if stated, rate contract validity, any extension provisions."

}}"""


FINAL_USER_PROMPT = (
    "Below are extractions from two halves of an RFP document. "
    "Combine them and produce BOTH the summary and scorer_input JSON objects "
    "as described in the system prompt.\n\n"
    "CRITICAL for scorer_input.resource_requirements:\n"
    "  • Produce ONE string per distinct role — never merge roles.\n"
    "  • If the RFP has a staffing table with N rows, produce N strings.\n"
    "  • Format: '<Role Name> — <count> resources — minimum <X> years experience'\n"
    "  • Copy role names verbatim — do not paraphrase or abbreviate.\n\n"
    "For all scorer_input fields: copy clauses VERBATIM — do not paraphrase.\n"
    'If information is not found use "Not specified" for strings and [] for lists.\n\n'
    "RFP CONTENT:\n{rfp_content}\n\n"
    'Respond ONLY with the JSON object containing "summary" and "scorer_input". '
    "No markdown, no code fences, no preamble."
)