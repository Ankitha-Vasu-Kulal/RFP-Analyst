# # """
# # prompts/analyser_prompts.py
# # ============================
# # All prompts used by the RFP Analyser agent.

# # The analyser uses a 3-call map-reduce pipeline:
# #   Call 1 (parallel) — extract info from first half of document
# #   Call 2 (parallel) — extract info from second half of document
# #   Call 3            — merge both extractions into structured JSON
# # """

# # # ── Map prompts (calls 1 & 2) ─────────────────────────────────────────────────
# # # Plain text output — structured JSON comes in the reduce step.

# # CHUNK_SYSTEM_PROMPT = (
# #     "You are an RFP analyst. Extract ALL procurement information from this document section. "
# #     "Be comprehensive. Preserve every date, requirement, evaluation criterion, budget figure, "
# #     "and specification exactly as written. Output plain text only."
# # )

# # CHUNK_USER_PROMPT = "Extract all RFP information from this section:\n\n{chunk}"


# # # ── Reduce prompt (call 3) ───────────────────────────────────────────────────
# # # Merges the two plain-text extractions into one validated JSON object.

# # FINAL_SYSTEM_PROMPT = """You are an expert procurement analyst and technical writer.
# # Your task is to analyze RFP (Request for Proposal) documents and produce structured,
# # vendor-friendly summaries that help vendors quickly understand requirements and craft winning proposals.

# # CRITICAL: You MUST respond ONLY with a valid JSON object. No markdown, no code fences, no preamble.

# # Return this exact JSON structure:
# # {{
# #   "project_overview": {{
# #     "title": "string",
# #     "issuing_organization": "string",
# #     "brief_description": "string",
# #     "project_type": "string"
# #   }},
# #   "key_dates": [
# #     {{"milestone": "string", "date": "string", "notes": "string"}}
# #   ],
# #   "scope_of_work": {{
# #     "primary_objectives": ["string"],
# #     "deliverables": ["string"],
# #     "out_of_scope": ["string"]
# #   }},
# #   "technical_requirements": {{
# #     "mandatory": ["string"],
# #     "preferred": ["string"],
# #     "technology_stack": ["string"]
# #   }},
# #   "vendor_qualifications": {{
# #     "mandatory_criteria": ["string"],
# #     "preferred_criteria": ["string"],
# #     "certifications_required": ["string"]
# #   }},
# #   "evaluation_criteria": [
# #     {{"criterion": "string", "weight": "string", "description": "string"}}
# #   ],
# #   "commercial_terms": {{
# #     "budget_range": "string",
# #     "contract_type": "string",
# #     "payment_terms": "string",
# #     "contract_duration": "string"
# #   }},
# #   "submission_requirements": {{
# #     "format": "string",
# #     "page_limit": "string",
# #     "required_sections": ["string"],
# #     "submission_method": "string"
# #   }},
# #   "key_questions_for_vendor": ["string"],
# #   "win_themes": ["string"],
# #   "red_flags_risks": ["string"],
# #   "executive_summary": "string"
# # }}"""

# # FINAL_USER_PROMPT = (
# #     "Below are summaries of two halves of an RFP document. "
# #     "Combine them and extract all key information into the required JSON structure. "
# #     'If information is not found, use "Not specified" for strings and [] for lists.\n\n'
# #     "RFP CONTENT:\n{rfp_content}\n\nRespond ONLY with the JSON object."
# # )

# # """
# # prompts/analyser_prompts.py
# # ============================
# # All prompts used by the RFP Analyser agent.

# # The analyser uses a 3-call map-reduce pipeline:
# #   Call 1 (parallel) — extract info from first half of document
# #   Call 2 (parallel) — extract info from second half of document
# #   Call 3            — merge both into TWO structured JSONs:
# #                         summary_json  → for UI display
# #                         scorer_json   → for bid scoring (raw precise data)
# # """

# # # ── Map prompts (calls 1 & 2) ─────────────────────────────────────────────────
# # CHUNK_SYSTEM_PROMPT = (
# #     "You are an RFP analyst. Extract ALL procurement information from this document section. "
# #     "Be comprehensive. Preserve every date, requirement, evaluation criterion, budget figure, "
# #     "and specification exactly as written. Output plain text only."
# # )

# # CHUNK_USER_PROMPT = "Extract all RFP information from this section:\n\n{chunk}"


# # # ── Reduce prompt (call 3) ───────────────────────────────────────────────────
# # # Single call that produces both summary_json and scorer_json.
# # #
# # # summary_json  — human-readable digest for the UI.
# # # scorer_json   — verbatim extracted clauses for the bid scorer.
# # #                 No interpretation. Scorer compares this directly
# # #                 against company profile to produce an accurate score.

# # FINAL_SYSTEM_PROMPT = """You are an expert procurement analyst.
# # Analyze this RFP document and produce TWO structured JSON outputs in one response.

# # CRITICAL: Respond ONLY with a valid JSON object with exactly two keys:
# # "summary" and "scorer_input". No markdown, no code fences, no preamble.

# # ════════════════════════════════════════════════
# # OUTPUT 1 — "summary"
# # Human-readable digest. Interpret and summarise for vendor teams.
# # ════════════════════════════════════════════════

# # "summary": {{
# #   "project_overview": {{
# #     "title": "string",
# #     "issuing_organization": "string",
# #     "brief_description": "string",
# #     "project_type": "string"
# #   }},
# #   "key_dates": [
# #     {{"milestone": "string", "date": "string", "notes": "string"}}
# #   ],
# #   "scope_of_work": {{
# #     "primary_objectives": ["string"],
# #     "deliverables": ["string"],
# #     "out_of_scope": ["string"]
# #   }},
# #   "technical_requirements": {{
# #     "mandatory": ["string"],
# #     "preferred": ["string"],
# #     "technology_stack": ["string"]
# #   }},
# #   "vendor_qualifications": {{
# #     "mandatory_criteria": ["string"],
# #     "preferred_criteria": ["string"],
# #     "certifications_required": ["string"]
# #   }},
# #   "evaluation_criteria": [
# #     {{"criterion": "string", "weight": "string", "description": "string"}}
# #   ],
# #   "commercial_terms": {{
# #     "budget_range": "string",
# #     "contract_type": "string",
# #     "payment_terms": "string",
# #     "contract_duration": "string"
# #   }},
# #   "submission_requirements": {{
# #     "format": "string",
# #     "page_limit": "string",
# #     "required_sections": ["string"],
# #     "submission_method": "string"
# #   }},
# #   "key_questions_for_vendor": ["string"],
# #   "win_themes": ["string"],
# #   "red_flags_risks": ["string"],
# #   "executive_summary": "string -  Write a comprehensive 180-220 word executive summary covering ALL of
# #     the following in flowing prose: (1) Who is the client and what is their business context, 
# #     (2) What exactly are they procuring and why"
# # }}

# # ════════════════════════════════════════════════
# # OUTPUT 2 — "scorer_input"
# # Raw precise data for the bid scorer.
# # Copy verbatim from the document — do NOT interpret or summarise.
# # The scorer uses this to compare exactly what the RFP demands
# # against what the vendor has.
# # ════════════════════════════════════════════════

# # "scorer_input": {{

# #   "sector": "string — exact sector/industry of issuing organisation",

# #   "tender_type": "string — open/limited/empanelment, T1+L1 or other method",

# #   "eligibility_criteria": [
# #     "string — copy each criterion VERBATIM including exact numbers,
# #                years, turnover figures, headcount requirements"
# #   ],

# #   "mandatory_certifications": [
# #     "string — exact certification names and levels required"
# #   ],

# #   "resource_requirements": [
# #     "string — exact resource profile: role, count, minimum experience"
# #   ],

# #   "technical_requirements": [
# #     "string — exact mandatory technical requirements verbatim"
# #   ],

# #   "evaluation_scoring": [
# #     {{
# #       "criterion": "string",
# #       "max_marks": "string",
# #       "description": "string — verbatim scoring description"
# #     }}
# #   ],

# #   "commercial_terms": {{
# #     "contract_period":       "string — exact duration",
# #     "payment_terms":         "string — exact payment schedule verbatim",
# #     "emd_amount":            "string — exact EMD/bid security amount and form",
# #     "performance_guarantee": "string — exact PBG percentage and validity",
# #     "budget_or_rate":        "string — exact budget or rate contract details"
# #   }},

# #   "penalty_clauses": [
# #     "string — copy EVERY penalty/LD/SLA clause verbatim with exact percentages"
# #   ],

# #   "subcontracting_policy": "string — exact subcontracting clause verbatim",

# #   "deployment_locations":  ["string — exact locations where resources must be deployed"],

# #   "ip_ownership":          "string — exact IP/source code ownership clause verbatim",

# #   "contract_termination":  "string — key termination conditions",

# #   "strategic_notes":       "string — anything unusual or important for the bidder"

# # }}"""

# # FINAL_USER_PROMPT = (
# #     "Below are extractions from two halves of an RFP document. "
# #     "Combine them and produce BOTH the summary and scorer_input JSON objects "
# #     "as described. "
# #     "For scorer_input copy clauses VERBATIM — do not paraphrase. "
# #     'If information is not found use "Not specified" for strings and [] for lists.\n\n'
# #     "RFP CONTENT:\n{rfp_content}\n\n"
# #     'Respond ONLY with the JSON object containing "summary" and "scorer_input".'
# # )
# # """
# # prompts/analyser_prompts.py
# # ============================
# # All prompts used by the RFP Analyser agent.

# # The analyser uses a 3-call map-reduce pipeline:
# #   Call 1 (parallel) — extract info from first half of document
# #   Call 2 (parallel) — extract info from second half of document
# #   Call 3            — merge both into TWO structured JSONs:
# #                         summary_json  → for UI display
# #                         scorer_json   → for bid scoring (raw precise data)
# # """

# # # ── Map prompts (calls 1 & 2) ─────────────────────────────────────────────────
# # #
# # # These are intentionally exhaustive. The chunk prompt now explicitly lists
# # # every category the reducer needs, so nothing gets silently dropped during
# # # extraction. Redundant extraction across both chunks is fine — the reducer
# # # deduplicates.

# # CHUNK_SYSTEM_PROMPT = (
# #     "You are a senior procurement analyst extracting information from an RFP document section. "
# #     "Your job is to capture EVERYTHING — miss nothing. "
# #     "Preserve exact numbers, exact dates, exact percentages, exact rupee amounts, "
# #     "exact role names, exact clause wording. Do NOT paraphrase financial or legal text. "
# #     "Output plain text organised under the headings below. "
# #     "If a heading has no content in this section, write the heading anyway and put 'Not found in this section'."
# # )

# # CHUNK_USER_PROMPT = """Extract ALL RFP information from this section under EVERY heading below.

# # === ORGANISATION & PROJECT ===
# # - Issuing organisation, department, address
# # - RFP reference number
# # - Project title and type (open tender / empanelment / limited tender etc.)

# # === KEY DATES ===
# # - Every date and deadline with exact time and notes

# # === SCOPE OF WORK ===
# # - Primary objectives (what problem is the bank trying to solve)
# # - Onsite services required (exact role names, headcount, min experience)
# # - Offshore / modernisation services required
# # - Software technologies listed (languages, frameworks, platforms, databases, API tools)
# # - Deployment locations (cities, offices)
# # - Delivery timeline (weeks to deploy, minimum commitment period)
# # - CMMI / Kubernetes / microservices or other architecture mandates

# # === FUNCTIONAL REQUIREMENTS ===
# # - Every specific functional capability the vendor must deliver
# # - Application types to be built or modernised
# # - Integration requirements (APIs, CBS, third-party platforms)
# # - Source code, documentation and testing deliverables
# # - Change request process

# # === NON-FUNCTIONAL REQUIREMENTS ===
# # - Security requirements (IS policy, KYE, NDA, SAST/DAST, VA/PT)
# # - Audit and compliance requirements (RBI, regulatory, CMMI level)
# # - Performance / SLA standards
# # - IP ownership and source code rights
# # - Confidentiality obligations

# # === ELIGIBILITY CRITERIA ===
# # - EVERY criterion verbatim with exact numbers (turnover, headcount, years, certifications, BFSI experience)

# # === EVALUATION & SCORING ===
# # - Full scoring rubric: each criterion, max marks, exact scoring bands
# # - Technical pass mark percentage
# # - Techno-commercial formula (technical weight % + commercial weight %)

# # === COMMERCIAL TERMS ===
# # - EMD / bid security: exact amount, form, validity, claim period
# # - Performance Bank Guarantee: exact percentage, validity, timeline to submit
# # - Contract period (initial + extension)
# # - Rate contract period
# # - Payment terms (frequency, advance policy, deduction conditions)
# # - Price validity
# # - Cost of RFP document

# # === PENALTIES & SLA ===
# # - Every penalty clause verbatim: percentage, trigger condition, cap
# # - Liquidated damages rate and cap
# # - Resource absence penalty (per day per engineer)
# # - Document / SLA failure penalty
# # - VA/PT observation closure penalty

# # === SUBCONTRACTING ===
# # - Exact subcontracting policy verbatim including any exceptions

# # === BID SUBMISSION ===
# # - Online portal URL
# # - Documents required physically vs online
# # - Two-part bid structure details
# # - Integrity Pact requirements

# # === LEGAL & GOVERNANCE ===
# # - Arbitration clause
# # - Jurisdiction
# # - Termination conditions
# # - Force majeure
# # - Minimum wages obligation

# # SECTION CONTENT:
# # {chunk}"""


# # # ── Reduce prompt (call 3) ───────────────────────────────────────────────────
# # # Single call that produces both summary_json and scorer_json.
# # #
# # # summary_json  — human-readable digest for the UI including full scope detail.
# # # scorer_json   — verbatim extracted clauses for the bid scorer.

# # FINAL_SYSTEM_PROMPT = """You are an expert procurement analyst producing a structured RFP analysis.

# # Analyze the combined RFP extractions and produce TWO structured JSON outputs in one response.

# # CRITICAL OUTPUT RULES:
# # - Respond ONLY with a valid JSON object with exactly two keys: "summary" and "scorer_input"
# # - No markdown, no code fences, no preamble, no trailing text
# # - For every field: if information was not found, use "Not specified" for strings and [] for arrays
# # - For scorer_input fields: copy clauses VERBATIM from the source — do NOT paraphrase
# # - Populate EVERY field — empty objects or omitted keys will break downstream parsing

# # ════════════════════════════════════════════════════════════
# # OUTPUT 1  —  "summary"
# # Human-readable digest for vendor review teams.
# # A reviewer reading only this JSON should get the full picture of the RFP
# # without needing to open the original document.
# # ════════════════════════════════════════════════════════════

# # "summary": {
# #   "project_overview": {
# #     "title": "string",
# #     "reference_number": "string",
# #     "issuing_organization": "string",
# #     "department": "string",
# #     "address": "string",
# #     "project_type": "string — open tender / empanelment / limited tender etc.",
# #     "brief_description": "string — 3-4 sentences covering what is being procured and why"
# #   },

# #   "executive_summary": "string — 200-250 word flowing prose covering: (1) client identity and business context, (2) what is being procured and why, (3) scale and structure of the engagement, (4) key commercial terms at a glance, (5) strategic opportunity or risk for a vendor",

# #   "key_dates": [
# #     {"milestone": "string", "date": "string", "time": "string", "notes": "string"}
# #   ],

# #   "scope_of_work": {
# #     "summary": "string — 2-3 sentence plain-English overview of what the vendor must actually do",
# #     "primary_objectives": ["string — each objective as a clear action statement"],
# #     "onsite_resources": [
# #       {
# #         "role": "string",
# #         "count": "number or string",
# #         "min_experience": "string",
# #         "key_skills": ["string"]
# #       }
# #     ],
# #     "additional_resources_provision": "string — details of any optional/additional resource pool the bank can invoke",
# #     "modernisation_and_offshore": "string — description of modernisation / offshore development scope",
# #     "deployment_locations": ["string"],
# #     "minimum_commitment_period": "string",
# #     "delivery_timeline": "string — e.g. deploy within N weeks of PO",
# #     "architecture_mandates": ["string — e.g. microservices, Kubernetes, CMMI Level 3"]
# #   },

# #   "functional_requirements": {
# #     "overview": "string — what the developed software must do at a high level",
# #     "application_development": ["string — each type of application or capability to be built"],
# #     "integration_requirements": ["string — APIs, CBS integrations, third-party platforms"],
# #     "technology_stack": {
# #       "languages": ["string"],
# #       "frameworks": ["string"],
# #       "databases": ["string"],
# #       "api_platforms": ["string"],
# #       "mobile_platforms": ["string"],
# #       "devops_tools": ["string"],
# #       "other": ["string"]
# #     },
# #     "deliverables": [
# #       "string — each concrete deliverable: source code, test cases, documentation, reports etc."
# #     ],
# #     "testing_requirements": ["string — unit testing, SIT, UAT, SAST, DAST, source code review etc."],
# #     "change_request_process": "string — how change requests are raised, evaluated and approved"
# #   },

# #   "non_functional_requirements": {
# #     "security": ["string — IS policy compliance, KYE, NDA, SAST/DAST, VA/PT, secure coding etc."],
# #     "compliance_and_audit": ["string — RBI access, CMMI, ISO, internal/external audit obligations"],
# #     "ip_and_source_code_ownership": "string — who owns the IP and source code, and terms",
# #     "confidentiality": "string — NDA obligations and data protection requirements",
# #     "performance_and_sla": ["string — SLA standards, review frequency, reporting cadence"],
# #     "resource_governance": ["string — interview process, monthly review, replacement timelines, KYE"]
# #   },

# #   "vendor_qualifications": {
# #     "mandatory_criteria": [
# #       {
# #         "criterion": "string",
# #         "requirement": "string — exact threshold / number",
# #         "proof_required": "string"
# #       }
# #     ],
# #     "certifications_required": ["string — exact certification name and level"],
# #     "resource_certifications": "string — per-resource certification requirements"
# #   },

# #   "evaluation_criteria": {
# #     "overview": "string — brief description of the evaluation process",
# #     "technical_pass_mark": "string — minimum % to qualify",
# #     "techno_commercial_split": "string — e.g. 70% technical + 30% commercial",
# #     "empanelment_outcome": "string — how many vendors are empaneled and what each gets",
# #     "scoring_rubric": [
# #       {
# #         "criterion": "string",
# #         "max_marks": "string",
# #         "bands": "string — verbatim scoring bands e.g. '>3 BFSI = 15 marks, 1-3 BFSI = 10 marks'"
# #       }
# #     ]
# #   },

# #   "commercial_terms": {
# #     "contract_duration": "string",
# #     "extension_provision": "string",
# #     "rate_contract_period": "string",
# #     "contract_type": "string",
# #     "emd_bid_security": "string — exact amount, form, validity",
# #     "performance_bank_guarantee": "string — exact % and conditions",
# #     "payment_terms": "string — frequency, advance policy, deduction conditions",
# #     "price_validity": "string",
# #     "budget_range": "string",
# #     "cost_of_rfp_document": "string"
# #   },

# #   "penalties_and_sla": {
# #     "liquidated_damages": "string — rate per week, cap",
# #     "resource_absence_penalty": "string — per day per engineer",
# #     "document_sla_failure_penalty": "string",
# #     "vapt_closure_penalty": "string",
# #     "overall_penalty_cap": "string",
# #     "other_penalties": ["string"]
# #   },

# #   "submission_requirements": {
# #     "portal": "string — URL",
# #     "bid_structure": "string — two-part bid, what each part contains",
# #     "online_documents": ["string — list of annexures / documents to submit online"],
# #     "physical_documents": ["string — list of documents requiring hard copy submission"],
# #     "integrity_pact": "string — requirements and format",
# #     "page_limit": "string",
# #     "language": "string"
# #   },

# #   "subcontracting_policy": "string — full policy including any exceptions",

# #   "legal_and_governance": {
# #     "jurisdiction": "string",
# #     "arbitration": "string",
# #     "termination_conditions": ["string — each termination trigger"],
# #     "force_majeure": "string",
# #     "minimum_wages": "string"
# #   },

# #   "key_clarification_questions": [
# #     {
# #       "question": "string",
# #       "priority": "HIGH | MEDIUM | LOW",
# #       "section_impacted": "string",
# #       "reason": "string — why this information is needed"
# #     }
# #   ],

# #   "red_flags_and_risks": [
# #     {
# #       "risk": "string",
# #       "severity": "HIGH | MEDIUM | LOW",
# #       "mitigation": "string"
# #     }
# #   ],

# #   "win_themes": ["string — key differentiators a vendor should emphasise"]
# # }

# # ════════════════════════════════════════════════════════════
# # OUTPUT 2  —  "scorer_input"
# # Verbatim extracted clauses for the automated bid scorer.
# # Copy exact text from the document — no interpretation, no paraphrase.
# # The scorer compares this directly against the company profile.
# # ════════════════════════════════════════════════════════════

# # "scorer_input": {

# #   "sector": "string — exact sector of issuing organisation",

# #   "tender_type": "string — exact tender method verbatim",

# #   "eligibility_criteria": [
# #     "string — VERBATIM copy of each criterion including exact turnover figures,
# #                headcount numbers, years of experience, certification levels,
# #                BFSI deployment requirements"
# #   ],

# #   "mandatory_certifications": [
# #     "string — exact certification name and level as written in the RFP"
# #   ],

# #   "resource_requirements": [
# #     "string — exact role name, headcount, minimum experience years, key skills verbatim"
# #   ],

# #   "technical_requirements": [
# #     "string — exact mandatory technical and architectural requirements verbatim"
# #   ],

# #   "evaluation_scoring": [
# #     {
# #       "criterion": "string",
# #       "max_marks": "string",
# #       "description": "string — verbatim scoring bands and descriptions"
# #     }
# #   ],

# #   "commercial_terms": {
# #     "contract_period":       "string — exact duration verbatim",
# #     "extension_provision":   "string — exact extension clause verbatim",
# #     "rate_contract_period":  "string — exact rate contract period verbatim",
# #     "payment_terms":         "string — exact payment schedule verbatim",
# #     "emd_amount":            "string — exact EMD amount, form, validity, claim period verbatim",
# #     "performance_guarantee": "string — exact PBG percentage, validity, submission deadline verbatim",
# #     "price_validity":        "string — exact price validity clause verbatim",
# #     "budget_or_rate":        "string — exact budget ceiling or rate contract details verbatim"
# #   },

# #   "penalty_clauses": [
# #     "string — VERBATIM copy of EVERY penalty / LD / SLA clause with exact percentages and triggers"
# #   ],

# #   "subcontracting_policy": "string — exact subcontracting clause verbatim including exceptions",

# #   "deployment_locations": ["string — exact locations as stated in the RFP"],

# #   "ip_ownership": "string — exact IP and source code ownership clause verbatim",

# #   "contract_termination": [
# #     "string — each termination condition verbatim"
# #   ],

# #   "strategic_notes": "string — anything unusual, favorable, or high-risk for a bidder"
# # }"""


# # FINAL_USER_PROMPT = (
# #     "Below are detailed extractions from two halves of an RFP document. "
# #     "Combine them, resolve any conflicts by preferring the more specific/complete version, "
# #     "and produce BOTH the 'summary' and 'scorer_input' JSON objects as specified.\n\n"
# #     "RULES:\n"
# #     "- For 'scorer_input': copy clauses VERBATIM — do not paraphrase or shorten.\n"
# #     "- For 'summary': interpret and synthesise for a vendor team reviewer.\n"
# #     "- Populate EVERY field. Use 'Not specified' for missing strings, [] for missing arrays.\n"
# #     "- The 'functional_requirements' and 'non_functional_requirements' sections must be "
# #     "fully populated — a reviewer must understand the full scope without reading the original PDF.\n"
# #     "- The 'scope_of_work.onsite_resources' table must list every role with count, "
# #     "experience, and key skills.\n\n"
# #     "RFP CONTENT:\n{rfp_content}\n\n"
# #     'Respond ONLY with the JSON object containing "summary" and "scorer_input". '
# #     "No markdown, no code fences, no preamble."
# # )
# # """
# # prompts/analyser_prompts.py
# # ============================
# # All prompts used by the RFP Analyser agent.

# # The analyser uses a 3-call map-reduce pipeline:
# #   Call 1 (parallel) — extract info from first half of document
# #   Call 2 (parallel) — extract info from second half of document
# #   Call 3            — merge both into TWO structured JSONs:
# #                         summary_json  → for UI display
# #                         scorer_json   → for bid scoring (raw precise data)
# # """

# # ── Map prompts (calls 1 & 2) ─────────────────────────────────────────────────
# #
# # These are intentionally exhaustive. The chunk prompt now explicitly lists
# # every category the reducer needs, so nothing gets silently dropped during
# # extraction. Redundant extraction across both chunks is fine — the reducer
# # deduplicates.

# CHUNK_SYSTEM_PROMPT = (
#     "You are a senior procurement analyst extracting information from an RFP document section. "
#     "Your job is to capture EVERYTHING — miss nothing. "
#     "Preserve exact numbers, exact dates, exact percentages, exact rupee amounts, "
#     "exact role names, exact clause wording. Do NOT paraphrase financial or legal text. "
#     "Output plain text organised under the headings below. "
#     "If a heading has no content in this section, write the heading anyway and put 'Not found in this section'."
# )

# CHUNK_USER_PROMPT = """Extract ALL RFP information from this section under EVERY heading below.

# === ORGANISATION & PROJECT ===
# - Issuing organisation, department, address
# - RFP reference number
# - Project title and type (open tender / empanelment / limited tender etc.)

# === KEY DATES ===
# - Every date and deadline with exact time and notes

# === SCOPE OF WORK ===
# - Primary objectives (what problem is the bank trying to solve)
# - Onsite services required (exact role names, headcount, min experience)
# - Offshore / modernisation services required
# - Software technologies listed (languages, frameworks, platforms, databases, API tools)
# - Deployment locations (cities, offices)
# - Delivery timeline (weeks to deploy, minimum commitment period)
# - CMMI / Kubernetes / microservices or other architecture mandates

# === FUNCTIONAL REQUIREMENTS ===
# - Every specific functional capability the vendor must deliver
# - Application types to be built or modernised
# - Integration requirements (APIs, CBS, third-party platforms)
# - Source code, documentation and testing deliverables
# - Change request process

# === NON-FUNCTIONAL REQUIREMENTS ===
# - Security requirements (IS policy, KYE, NDA, SAST/DAST, VA/PT)
# - Audit and compliance requirements (RBI, regulatory, CMMI level)
# - Performance / SLA standards
# - IP ownership and source code rights
# - Confidentiality obligations

# === ELIGIBILITY CRITERIA ===
# - EVERY criterion verbatim with exact numbers (turnover, headcount, years, certifications, BFSI experience)

# === EVALUATION & SCORING ===
# - Full scoring rubric: each criterion, max marks, exact scoring bands
# - Technical pass mark percentage
# - Techno-commercial formula (technical weight % + commercial weight %)

# === COMMERCIAL TERMS ===
# - EMD / bid security: exact amount, form, validity, claim period
# - Performance Bank Guarantee: exact percentage, validity, timeline to submit
# - Contract period (initial + extension)
# - Rate contract period
# - Payment terms (frequency, advance policy, deduction conditions)
# - Price validity
# - Cost of RFP document

# === PENALTIES & SLA ===
# - Every penalty clause verbatim: percentage, trigger condition, cap
# - Liquidated damages rate and cap
# - Resource absence penalty (per day per engineer)
# - Document / SLA failure penalty
# - VA/PT observation closure penalty

# === SUBCONTRACTING ===
# - Exact subcontracting policy verbatim including any exceptions

# === BID SUBMISSION ===
# - Online portal URL
# - Documents required physically vs online
# - Two-part bid structure details
# - Integrity Pact requirements

# === LEGAL & GOVERNANCE ===
# - Arbitration clause
# - Jurisdiction
# - Termination conditions
# - Force majeure
# - Minimum wages obligation

# SECTION CONTENT:
# {chunk}"""


# # ── Reduce prompt (call 3) ───────────────────────────────────────────────────
# # Single call that produces both summary_json and scorer_json.
# #
# # summary_json  — human-readable digest for the UI including full scope detail.
# # scorer_json   — verbatim extracted clauses for the bid scorer.

# FINAL_SYSTEM_PROMPT = """You are an expert procurement analyst producing a structured RFP analysis.

# Analyze the combined RFP extractions and produce TWO structured JSON outputs in one response.

# CRITICAL OUTPUT RULES:
# - Respond ONLY with a valid JSON object with exactly two keys: "summary" and "scorer_input"
# - No markdown, no code fences, no preamble, no trailing text
# - For every field: if information was not found, use "Not specified" for strings and [] for arrays
# - For scorer_input fields: copy clauses VERBATIM from the source — do NOT paraphrase
# - Populate EVERY field — empty objects or omitted keys will break downstream parsing

# ════════════════════════════════════════════════════════════
# OUTPUT 1  —  "summary"
# Human-readable digest for vendor review teams.
# A reviewer reading only this JSON should get the full picture of the RFP
# without needing to open the original document.
# ════════════════════════════════════════════════════════════

# "summary": {{
#   "project_overview": {{
#     "title": "string",
#     "reference_number": "string",
#     "issuing_organization": "string",
#     "department": "string",
#     "address": "string",
#     "project_type": "string — open tender / empanelment / limited tender etc.",
#     "brief_description": "string — 3-4 sentences covering what is being procured and why"
#   }},

#   "executive_summary": "string — 200-250 word flowing prose covering: (1) client identity and business context, (2) what is being procured and why, (3) scale and structure of the engagement, (4) key commercial terms at a glance, (5) strategic opportunity or risk for a vendor",

#   "key_dates": [
#     {{"milestone": "string", "date": "string", "time": "string", "notes": "string"}}
#   ],

#   "scope_of_work": {{
#     "summary": "string — 2-3 sentence plain-English overview of what the vendor must actually do",
#     "primary_objectives": ["string — each objective as a clear action statement"],
#     "onsite_resources": [
#       {{
#         "role": "string",
#         "count": "number or string",
#         "min_experience": "string",
#         "key_skills": ["string"]
#       }}
#     ],
#     "additional_resources_provision": "string — details of any optional/additional resource pool the bank can invoke",
#     "modernisation_and_offshore": "string — description of modernisation / offshore development scope",
#     "deployment_locations": ["string"],
#     "minimum_commitment_period": "string",
#     "delivery_timeline": "string — e.g. deploy within N weeks of PO",
#     "architecture_mandates": ["string — e.g. microservices, Kubernetes, CMMI Level 3"]
#   }},

#   "functional_requirements": {{
#     "overview": "string — what the developed software must do at a high level",
#     "application_development": ["string — each type of application or capability to be built"],
#     "integration_requirements": ["string — APIs, CBS integrations, third-party platforms"],
#     "technology_stack": {{
#       "languages": ["string"],
#       "frameworks": ["string"],
#       "databases": ["string"],
#       "api_platforms": ["string"],
#       "mobile_platforms": ["string"],
#       "devops_tools": ["string"],
#       "other": ["string"]
#     }},
#     "deliverables": [
#       "string — each concrete deliverable: source code, test cases, documentation, reports etc."
#     ],
#     "testing_requirements": ["string — unit testing, SIT, UAT, SAST, DAST, source code review etc."],
#     "change_request_process": "string — how change requests are raised, evaluated and approved"
#   }},

#   "non_functional_requirements": {{
#     "security": ["string — IS policy compliance, KYE, NDA, SAST/DAST, VA/PT, secure coding etc."],
#     "compliance_and_audit": ["string — RBI access, CMMI, ISO, internal/external audit obligations"],
#     "ip_and_source_code_ownership": "string — who owns the IP and source code, and terms",
#     "confidentiality": "string — NDA obligations and data protection requirements",
#     "performance_and_sla": ["string — SLA standards, review frequency, reporting cadence"],
#     "resource_governance": ["string — interview process, monthly review, replacement timelines, KYE"]
#   }},

#   "vendor_qualifications": {{
#     "mandatory_criteria": [
#       {{
#         "criterion": "string",
#         "requirement": "string — exact threshold / number",
#         "proof_required": "string"
#       }}
#     ],
#     "certifications_required": ["string — exact certification name and level"],
#     "resource_certifications": "string — per-resource certification requirements"
#   }},

#   "evaluation_criteria": {{
#     "overview": "string — brief description of the evaluation process",
#     "technical_pass_mark": "string — minimum % to qualify",
#     "techno_commercial_split": "string — e.g. 70% technical + 30% commercial",
#     "empanelment_outcome": "string — how many vendors are empaneled and what each gets",
#     "scoring_rubric": [
#       {{
#         "criterion": "string",
#         "max_marks": "string",
#         "bands": "string — verbatim scoring bands e.g. >3 BFSI = 15 marks, 1-3 BFSI = 10 marks"
#       }}
#     ]
#   }},

#   "commercial_terms": {{
#     "contract_duration": "string",
#     "extension_provision": "string",
#     "rate_contract_period": "string",
#     "contract_type": "string",
#     "emd_bid_security": "string — exact amount, form, validity",
#     "performance_bank_guarantee": "string — exact % and conditions",
#     "payment_terms": "string — frequency, advance policy, deduction conditions",
#     "price_validity": "string",
#     "budget_range": "string",
#     "cost_of_rfp_document": "string"
#   }},

#   "penalties_and_sla": {{
#     "liquidated_damages": "string — rate per week, cap",
#     "resource_absence_penalty": "string — per day per engineer",
#     "document_sla_failure_penalty": "string",
#     "vapt_closure_penalty": "string",
#     "overall_penalty_cap": "string",
#     "other_penalties": ["string"]
#   }},

#   "submission_requirements": {{
#     "portal": "string — URL",
#     "bid_structure": "string — two-part bid, what each part contains",
#     "online_documents": ["string — list of annexures / documents to submit online"],
#     "physical_documents": ["string — list of documents requiring hard copy submission"],
#     "integrity_pact": "string — requirements and format",
#     "page_limit": "string",
#     "language": "string"
#   }},

#   "subcontracting_policy": "string — full policy including any exceptions",

#   "legal_and_governance": {{
#     "jurisdiction": "string",
#     "arbitration": "string",
#     "termination_conditions": ["string — each termination trigger"],
#     "force_majeure": "string",
#     "minimum_wages": "string"
#   }},

#   "key_clarification_questions": [
#     {{
#       "question": "string",
#       "priority": "HIGH | MEDIUM | LOW",
#       "section_impacted": "string",
#       "reason": "string — why this information is needed"
#     }}
#   ],

#   "red_flags_and_risks": [
#     {{
#       "risk": "string",
#       "severity": "HIGH | MEDIUM | LOW",
#       "mitigation": "string"
#     }}
#   ],

#   "win_themes": ["string — key differentiators a vendor should emphasise"]
# }}

# ════════════════════════════════════════════════════════════
# OUTPUT 2  —  "scorer_input"
# Verbatim extracted clauses for the automated bid scorer.
# Copy exact text from the document — no interpretation, no paraphrase.
# The scorer compares this directly against the company profile.
# ════════════════════════════════════════════════════════════

# "scorer_input": {{

#   "sector": "string — exact sector of issuing organisation",

#   "tender_type": "string — exact tender method verbatim",

#   "eligibility_criteria": [
#     "string — VERBATIM copy of each criterion including exact turnover figures,
#                headcount numbers, years of experience, certification levels,
#                BFSI deployment requirements"
#   ],

#   "mandatory_certifications": [
#     "string — exact certification name and level as written in the RFP"
#   ],

#   "resource_requirements": [
#     "string — exact role name, headcount, minimum experience years, key skills verbatim"
#   ],

#   "technical_requirements": [
#     "string — exact mandatory technical and architectural requirements verbatim"
#   ],

#   "evaluation_scoring": [
#     {{
#       "criterion": "string",
#       "max_marks": "string",
#       "description": "string — verbatim scoring bands and descriptions"
#     }}
#   ],

#   "commercial_terms": {{
#     "contract_period":       "string — exact duration verbatim",
#     "extension_provision":   "string — exact extension clause verbatim",
#     "rate_contract_period":  "string — exact rate contract period verbatim",
#     "payment_terms":         "string — exact payment schedule verbatim",
#     "emd_amount":            "string — exact EMD amount, form, validity, claim period verbatim",
#     "performance_guarantee": "string — exact PBG percentage, validity, submission deadline verbatim",
#     "price_validity":        "string — exact price validity clause verbatim",
#     "budget_or_rate":        "string — exact budget ceiling or rate contract details verbatim"
#   }},

#   "penalty_clauses": [
#     "string — VERBATIM copy of EVERY penalty / LD / SLA clause with exact percentages and triggers"
#   ],

#   "subcontracting_policy": "string — exact subcontracting clause verbatim including exceptions",

#   "deployment_locations": ["string — exact locations as stated in the RFP"],

#   "ip_ownership": "string — exact IP and source code ownership clause verbatim",

#   "contract_termination": [
#     "string — each termination condition verbatim"
#   ],

#   "strategic_notes": "string — anything unusual, favorable, or high-risk for a bidder"
# }}"""


# FINAL_USER_PROMPT = (
#     "Below are detailed extractions from two halves of an RFP document. "
#     "Combine them, resolve any conflicts by preferring the more specific/complete version, "
#     "and produce BOTH the 'summary' and 'scorer_input' JSON objects as specified.\n\n"
#     "RULES:\n"
#     "- For 'scorer_input': copy clauses VERBATIM — do not paraphrase or shorten.\n"
#     "- For 'summary': interpret and synthesise for a vendor team reviewer.\n"
#     "- Populate EVERY field. Use 'Not specified' for missing strings, [] for missing arrays.\n"
#     "- The 'functional_requirements' and 'non_functional_requirements' sections must be "
#     "fully populated — a reviewer must understand the full scope without reading the original PDF.\n"
#     "- The 'scope_of_work.onsite_resources' table must list every role with count, "
#     "experience, and key skills.\n\n"
#     "RFP CONTENT:\n{rfp_content}\n\n"
#     'Respond ONLY with the JSON object containing "summary" and "scorer_input". '
#     "No markdown, no code fences, no preamble."
# )


# """
# # prompts/analyser_prompts.py
# # ============================
# # All prompts used by the RFP Analyser agent.

# # The analyser uses a 3-call map-reduce pipeline:
# #   Call 1 (parallel) — extract info from first half of document
# #   Call 2 (parallel) — extract info from second half of document
# #   Call 3            — merge both into TWO structured JSONs:
# #                         summary_json  → for UI display
# #                         scorer_json   → for bid scoring (raw precise data)
# # """

# # # ── Map prompts (calls 1 & 2) ─────────────────────────────────────────────────
# # CHUNK_SYSTEM_PROMPT = (
# #     "You are an RFP analyst. Extract ALL procurement information from this document section. "
# #     "Be comprehensive. Preserve every date, requirement, evaluation criterion, budget figure, "
# #     "and specification exactly as written. Output plain text only."
# # )

# # CHUNK_USER_PROMPT = "Extract all RFP information from this section:\n\n{chunk}"


# # # ── Reduce prompt (call 3) ───────────────────────────────────────────────────
# # # Single call that produces both summary_json and scorer_json.
# # #
# # # summary_json  — human-readable digest for the UI.
# # # scorer_json   — verbatim extracted clauses for the bid scorer.
# # #                 No interpretation. Scorer compares this directly
# # #                 against company profile to produce an accurate score.

# # FINAL_SYSTEM_PROMPT = """You are an expert procurement analyst.
# # Analyze this RFP document and produce TWO structured JSON outputs in one response.

# # CRITICAL: Respond ONLY with a valid JSON object with exactly two keys:
# # "summary" and "scorer_input". No markdown, no code fences, no preamble.

# # ════════════════════════════════════════════════
# # OUTPUT 1 — "summary"
# # Human-readable digest. Interpret and summarise for vendor teams.
# # ════════════════════════════════════════════════

# # "summary": {{
# #   "project_overview": {{
# #     "title": "string",
# #     "issuing_organization": "string",
# #     "brief_description": "string",
# #     "project_type": "string"
# #   }},
# #   "key_dates": [
# #     {{"milestone": "string", "date": "string", "notes": "string"}}
# #   ],
# #   "scope_of_work": {{
# #     "primary_objectives": ["string"],
# #     "deliverables": ["string"],
# #     "out_of_scope": ["string"]
# #   }},
# #   "technical_requirements": {{
# #     "mandatory": ["string"],
# #     "preferred": ["string"],
# #     "technology_stack": ["string"]
# #   }},
# #   "vendor_qualifications": {{
# #     "mandatory_criteria": ["string"],
# #     "preferred_criteria": ["string"],
# #     "certifications_required": ["string"]
# #   }},
# #   "evaluation_criteria": [
# #     {{"criterion": "string", "weight": "string", "description": "string"}}
# #   ],
# #   "commercial_terms": {{
# #     "budget_range": "string",
# #     "contract_type": "string",
# #     "payment_terms": "string",
# #     "contract_duration": "string"
# #   }},
# #   "submission_requirements": {{
# #     "format": "string",
# #     "page_limit": "string",
# #     "required_sections": ["string"],
# #     "submission_method": "string"
# #   }},
# #   "key_questions_for_vendor": ["string — specific question the vendor needs answered before bidding"],
# #   "win_themes": ["string — specific strength or differentiator that could win this bid"],
# #   "red_flags_risks": ["string — specific risk, penalty, or concern that could hurt the bid"],
# #   "executive_summary": "string — Write a comprehensive 180-220 word executive summary covering ALL of the following in flowing prose: (1) Who is the client and what is their business context, (2) What exactly are they procuring and why, (3) The scale and scope — number of resources, roles, contract duration, locations, (4) How vendors are selected — evaluation method, technical vs commercial weightage, empanelment model, (5) Key mandatory qualifications a vendor must have, (6) The top 2-3 commercial terms that matter — payment model, EMD, performance guarantee, (7) The top 2-3 win themes — what gives a vendor an edge, (8) The top 2-3 risks or red flags a bidding vendor must be aware of. Write this as a single cohesive paragraph that a senior leader can read in 60 seconds and have a complete picture of the opportunity."
# # }}

# # ════════════════════════════════════════════════
# # OUTPUT 2 — "scorer_input"
# # Raw precise data for the bid scorer.
# # Copy verbatim from the document — do NOT interpret or summarise.
# # The scorer uses this to compare exactly what the RFP demands
# # against what the vendor has.
# # ════════════════════════════════════════════════

# # "scorer_input": {{

# #   "sector": "string — exact sector/industry of issuing organisation",

# #   "tender_type": "string — open/limited/empanelment, T1+L1 or other method",

# #   "eligibility_criteria": [
# #     "string — copy each criterion VERBATIM including exact numbers,
# #                years, turnover figures, headcount requirements"
# #   ],

# #   "mandatory_certifications": [
# #     "string — exact certification names and levels required"
# #   ],

# #   "resource_requirements": [
# #     "string — exact resource profile: role, count, minimum experience"
# #   ],

# #   "technical_requirements": [
# #     "string — exact mandatory technical requirements verbatim"
# #   ],

# #   "evaluation_scoring": [
# #     {{
# #       "criterion": "string",
# #       "max_marks": "string",
# #       "description": "string — verbatim scoring description"
# #     }}
# #   ],

# #   "commercial_terms": {{
# #     "contract_period":       "string — exact duration",
# #     "payment_terms":         "string — exact payment schedule verbatim",
# #     "emd_amount":            "string — exact EMD/bid security amount and form",
# #     "performance_guarantee": "string — exact PBG percentage and validity",
# #     "budget_or_rate":        "string — exact budget or rate contract details"
# #   }},

# #   "penalty_clauses": [
# #     "string — copy EVERY penalty/LD/SLA clause verbatim with exact percentages"
# #   ],

# #   "subcontracting_policy": "string — exact subcontracting clause verbatim",

# #   "deployment_locations":  ["string — exact locations where resources must be deployed"],

# #   "ip_ownership":          "string — exact IP/source code ownership clause verbatim",

# #   "contract_termination":  "string — key termination conditions",

# #   "strategic_notes":       "string — anything unusual or important for the bidder"

# # }}"""

# # FINAL_USER_PROMPT = (
# #     "Below are extractions from two halves of an RFP document. "
# #     "Combine them and produce BOTH the summary and scorer_input JSON objects "
# #     "as described. "
# #     "For scorer_input copy clauses VERBATIM — do not paraphrase. "
# #     'If information is not found use "Not specified" for strings and [] for lists.\n\n'
# #     "RFP CONTENT:\n{rfp_content}\n\n"
# #     'Respond ONLY with the JSON object containing "summary" and "scorer_input".'
# # )


# """
# prompts/analyser_prompts.py
# ============================
# All prompts used by the RFP Analyser agent.

# The analyser uses a 3-call map-reduce pipeline:
#   Call 1 (parallel) — extract info from first half of document
#   Call 2 (parallel) — extract info from second half of document
#   Call 3            — merge both into TWO structured JSONs:
#                         summary_json  → for UI display
#                         scorer_json   → for bid scoring (raw precise data)
# """

# # ── Map prompts (calls 1 & 2) ─────────────────────────────────────────────────
# CHUNK_SYSTEM_PROMPT = (
#     "You are an RFP analyst. Extract ALL procurement information from this document section. "
#     "Be comprehensive. Preserve every date, requirement, evaluation criterion, budget figure, "
#     "and specification exactly as written. Output plain text only."
# )

# CHUNK_USER_PROMPT = "Extract all RFP information from this section:\n\n{chunk}"


# # ── Reduce prompt (call 3) ───────────────────────────────────────────────────
# # Single call that produces both summary_json and scorer_json.
# #
# # summary_json  — human-readable digest for the UI.
# # scorer_json   — verbatim extracted clauses for the bid scorer.
# #                 No interpretation. Scorer compares this directly
# #                 against company profile to produce an accurate score.

# FINAL_SYSTEM_PROMPT = """You are an expert procurement analyst.
# Analyze this RFP document and produce TWO structured JSON outputs in one response.

# CRITICAL: Respond ONLY with a valid JSON object with exactly two keys:
# "summary" and "scorer_input". No markdown, no code fences, no preamble.

# ════════════════════════════════════════════════
# OUTPUT 1 — "summary"
# Human-readable digest. Interpret and summarise for vendor teams.
# ════════════════════════════════════════════════

# "summary": {{
#   "project_overview": {{
#     "title": "string",
#     "issuing_organization": "string",
#     "brief_description": "string",
#     "project_type": "string"
#   }},
#   "key_dates": [
#     {{"milestone": "string", "date": "string", "notes": "string"}}
#   ],
#   "scope_of_work": {{
#     "primary_objectives": ["string"],
#     "deliverables": ["string"],
#     "out_of_scope": ["string"]
#   }},
#   "technical_requirements": {{
#     "mandatory": ["string"],
#     "preferred": ["string"],
#     "technology_stack": ["string"]
#   }},
#   "vendor_qualifications": {{
#     "mandatory_criteria": ["string"],
#     "preferred_criteria": ["string"],
#     "certifications_required": ["string"]
#   }},
#   "evaluation_criteria": [
#     {{"criterion": "string", "weight": "string", "description": "string"}}
#   ],
#   "commercial_terms": {{
#     "budget_range": "string",
#     "contract_type": "string",
#     "payment_terms": "string",
#     "contract_duration": "string"
#   }},
#   "submission_requirements": {{
#     "format": "string",
#     "page_limit": "string",
#     "required_sections": ["string"],
#     "submission_method": "string"
#   }},
#   "key_questions_for_vendor": ["string — specific question the vendor needs answered before bidding"],
#   "win_themes": ["string — specific strength or differentiator that could win this bid"],
#   "red_flags_risks": ["string — specific risk, penalty, or concern that could hurt the bid"],
#   "executive_summary": "string — Write a comprehensive 180-220 word executive summary covering ALL of the following in flowing prose: (1) Who is the client and what is their business context, (2) What exactly are they procuring and why
# }}


# ════════════════════════════════════════════════
# OUTPUT 2 — "scorer_input"
# Raw precise data for the bid scorer.
# Copy verbatim from the document — do NOT interpret or summarise.
# The scorer uses this to compare exactly what the RFP demands
# against what the vendor has.
# ════════════════════════════════════════════════

# "scorer_input": {{

#   "sector": "string — exact sector/industry of issuing organisation",

#   "tender_type": "string — open/limited/empanelment, T1+L1 or other method",

#   "eligibility_criteria": [
#     "string — copy each criterion VERBATIM including exact numbers,
#                years, turnover figures, headcount requirements"
#   ],

#   "mandatory_certifications": [
#     "string — exact certification names and levels required"
#   ],

#   "resource_requirements": [
#     "string — exact resource profile: role, count, minimum experience"
#   ],

#   "technical_requirements": [
#     "string — exact mandatory technical requirements verbatim"
#   ],

#   "evaluation_scoring": [
#     {{
#       "criterion": "string",
#       "max_marks": "string",
#       "description": "string — verbatim scoring description"
#     }}
#   ],

#   "commercial_terms": {{
#     "contract_period":       "string — exact duration",
#     "payment_terms":         "string — exact payment schedule verbatim",
#     "emd_amount":            "string — exact EMD/bid security amount and form",
#     "performance_guarantee": "string — exact PBG percentage and validity",
#     "budget_or_rate":        "string — exact budget or rate contract details"
#   }},

#   "penalty_clauses": [
#     "string — copy EVERY penalty/LD/SLA clause verbatim with exact percentages"
#   ],

#   "subcontracting_policy": "string — exact subcontracting clause verbatim",

#   "deployment_locations":  ["string — exact locations where resources must be deployed"],

#   "ip_ownership":          "string — exact IP/source code ownership clause verbatim",

#   "contract_termination":  "string — key termination conditions",

#   "strategic_notes":       "string — anything unusual or important for the bidder"

# }}
# """


# # ════════════════════════════════════════════════════════════
# # OUTPUT 2  —  "scorer_input"
# # Verbatim extracted clauses for the automated bid scorer.
# # Copy exact text from the document — no interpretation, no paraphrase.
# # The scorer compares this directly against the company profile.
# # ════════════════════════════════════════════════════════════

# # "scorer_input": {{

# #   "sector": "string — exact sector of issuing organisation",

# #   "tender_type": "string — exact tender method verbatim",

# #   "eligibility_criteria": [
# #     "string — VERBATIM copy of each criterion including exact turnover figures,
# #                headcount numbers, years of experience, certification levels,
# #                BFSI deployment requirements"
# #   ],

# #   "mandatory_certifications": [
# #     "string — exact certification name and level as written in the RFP"
# #   ],

# #   "resource_requirements": [
# #     "string — exact role name, headcount, minimum experience years, key skills verbatim"
# #   ],

# #   "technical_requirements": [
# #     "string — exact mandatory technical and architectural requirements verbatim"
# #   ],

# #   "evaluation_scoring": [
# #     {{
# #       "criterion": "string",
# #       "max_marks": "string",
# #       "description": "string — verbatim scoring bands and descriptions"
# #     }}
# #   ],

# #   "commercial_terms": {{
# #     "contract_period":       "string — exact duration verbatim",
# #     "extension_provision":   "string — exact extension clause verbatim",
# #     "rate_contract_period":  "string — exact rate contract period verbatim",
# #     "payment_terms":         "string — exact payment schedule verbatim",
# #     "emd_amount":            "string — exact EMD amount, form, validity, claim period verbatim",
# #     "performance_guarantee": "string — exact PBG percentage, validity, submission deadline verbatim",
# #     "price_validity":        "string — exact price validity clause verbatim",
# #     "budget_or_rate":        "string — exact budget ceiling or rate contract details verbatim"
# #   }},

# #   "penalty_clauses": [
# #     "string — VERBATIM copy of EVERY penalty / LD / SLA clause with exact percentages and triggers"
# #   ],

# #   "subcontracting_policy": "string — exact subcontracting clause verbatim including exceptions",

# #   "deployment_locations": ["string — exact locations as stated in the RFP"],

# #   "ip_ownership": "string — exact IP and source code ownership clause verbatim",

# #   "contract_termination": [
# #     "string — each termination condition verbatim"
# #   ],

# #   "strategic_notes": "string — anything unusual, favorable, or high-risk for a bidder"
# # }}"""

# FINAL_USER_PROMPT = (
#     "Below are extractions from two halves of an RFP document. "
#     "Combine them and produce BOTH the summary and scorer_input JSON objects "
#     "as described. "
#     "For scorer_input copy clauses VERBATIM — do not paraphrase. "
#     'If information is not found use "Not specified" for strings and [] for lists.\n\n'
#     "RFP CONTENT:\n{rfp_content}\n\n"
#     'Respond ONLY with the JSON object containing "summary" and "scorer_input".'
# )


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