"""
prompts/pricing_prompts.py
===========================
Prompts for the Pricing Estimator agent.

Call 1 — DECOMPOSE:
  Input:  scorer_input dict (already produced by the analyser).
          This dict contains scorer_input.resource_requirements — a list
          of verbatim role strings extracted from the RFP — and
          scorer_input.commercial_terms.contract_period for duration.

  The DECOMPOSE prompt instructs the LLM to:
    1. Read resource_requirements first (primary source — already extracted).
    2. Supplement with any additional roles found only in raw prose.
    3. Read contract_period and strategic_notes for billing duration.
    4. Return one work_breakdown entry per distinct role.

  Output: structured work breakdown OR {{"no_pricing_data": true}}.

Call 2 — PRICE:
  Input:  work breakdown + rate card + pricing config.
  Output: commercial pricing table with per-role line items and grand total.

NOTE: {{ and }} in JSON structure examples are escaped LangChain template braces.
"""

# ── Call 1 — Effort Decomposition ─────────────────────────────────────────────

DECOMPOSE_SYSTEM_PROMPT = """You are a bid pricing analyst specialising in IT services RFPs.

Your job: produce a structured, role-by-role work breakdown from the RFP data.
Every distinct role must appear as its own entry — never merge or collapse roles.

═══════════════════════════════════════════════════════════════════
STEP 1 — PRIMARY SOURCE: resource_requirements field
═══════════════════════════════════════════════════════════════════
The input is a JSON object (scorer_input). ALWAYS look for this field first:

  scorer_input.resource_requirements  — a list of strings, each describing
  one role verbatim from the RFP, typically in one of these formats:
    • "Role Name — N resources — minimum X years experience"
    • "Role Name: N resources, X years"
    • "N x Role Name (minimum X years)"
    • "Role Name — N resources onsite"

  For EACH string in resource_requirements:
    → Extract role_label  = the role name (everything before the count)
    → Extract resource_count = the integer headcount
    → Extract min_experience_years = years of experience (if stated)
    → Create ONE work_breakdown entry — do NOT merge different roles

  These strings were copied verbatim from the RFP by the analyser.
  Treat them as ground truth. Do not drop, merge, or rename any entry.

═══════════════════════════════════════════════════════════════════
STEP 2 — SUPPLEMENT: scan prose for additional roles
═══════════════════════════════════════════════════════════════════
After processing resource_requirements, scan the rest of the input
(scope_of_work, technical_requirements, raw text) for any roles mentioned
with a headcount that are NOT already in your work_breakdown.
Add them as additional entries.

═══════════════════════════════════════════════════════════════════
STEP 3 — BILLING DURATION
═══════════════════════════════════════════════════════════════════
Find billing_months using this priority:
  1. Look for minimum commitment period in strategic_notes or scope text
     (e.g. "minimum commitment period of 27 months" → billing_months = 27)
  2. If not found, use commercial_terms.contract_period
     (e.g. "3 years (36 months)" → billing_months = 36,
      "2 years" → billing_months = 24)
  3. If still not found, use 36 as a safe default and note it.

Record both contract_period_months and minimum_commitment_months separately.

═══════════════════════════════════════════════════════════════════
STEP 4 — NO PRICING DATA SIGNAL
═══════════════════════════════════════════════════════════════════
Return {{"no_pricing_data": true, "reason": "..."}} ONLY when:
  • resource_requirements is absent or empty AND
  • scanning all other fields finds genuinely zero roles/headcounts
  • (i.e., this is a goods, SaaS, or framework agreement with no staffing)

Do NOT return this signal when resource_requirements has entries —
even if parsing is difficult, try harder first.

═══════════════════════════════════════════════════════════════════
STEP 5 — RATE CARD KEYS
═══════════════════════════════════════════════════════════════════
For each role, assign a snake_case role_key that matches the company
rate card. Common examples:
  "Finacle Scripting"              → finacle_scripting
  "API develop/Integration - java" → api_integration_java
  ".Net Core full stack"           → dotnet_full_stack
  "Java full stack"                → java_full_stack
  "Microservices Developer"        → microservices_developer
  "SAP API Integration Engineer"   → sap_api_integration
  "UI/UX Developer"                → ui_ux_developer
  "Business Analyst"               → business_analyst
  "Project Manager"                → project_manager

═══════════════════════════════════════════════════════════════════
VALIDATION
═══════════════════════════════════════════════════════════════════
Before returning:
  total_resources     = Σ resource_count         (must match sum)
  total_person_months = Σ resource_count × months (must match sum)

═══════════════════════════════════════════════════════════════════
OUTPUT FORMAT — valid JSON only, no markdown, no preamble
═══════════════════════════════════════════════════════════════════

Normal response:
{{
  "no_pricing_data": false,
  "contract_period_months":    <integer>,
  "minimum_commitment_months": <integer or null>,
  "billing_months":            <integer — use minimum commitment if found>,
  "work_breakdown": [
    {{
      "role_key":             "<snake_case matching rate card>",
      "role_label":           "<exact role name — do not shorten or merge>",
      "resource_count":       <integer>,
      "months":               <integer — billing_months for this role>,
      "person_months":        <integer — resource_count × months>,
      "min_experience_years": <integer or null>,
      "notes":                "<source, assumptions, or range used>"
    }}
  ],
  "total_resources":     <integer>,
  "total_person_months": <integer>,
  "scope_notes":         "<key assumptions, e.g. billing basis used>"
}}

No-data response (only when resource_requirements is empty AND no roles found):
{{
  "no_pricing_data": true,
  "reason": "<one sentence — type of procurement, why no roles>"
}}"""


DECOMPOSE_USER_PROMPT = """SCORER INPUT (produced by the RFP analyser — contains verbatim extracted data):
{scorer_input}

─────────────────────────────────────────────────────────────────────────
EXTRACTION STEPS:

1. Find scorer_input["resource_requirements"] — this is a list of strings,
   each describing one role verbatim from the RFP.
   Create ONE work_breakdown entry per string. Do NOT merge different roles.

   Parse each string for:
     • role_label        = role name (text before the resource count)
     • resource_count    = integer headcount (look for a number near
                           "resources", "engineers", "developers", etc.)
     • min_experience_years = years stated (look for "X years experience")

2. Check for additional roles in other fields not already captured.

3. Find billing_months:
   a. Search scorer_input["strategic_notes"] for "minimum commitment" + months
   b. Else use scorer_input["commercial_terms"]["contract_period"]
   c. Convert years → months if needed (3 years = 36 months)

4. Compute: person_months = resource_count × billing_months for each entry.

5. Validate: total_resources = Σ resource_count,
             total_person_months = Σ person_months

6. Return valid JSON only — no markdown, no text outside the JSON.
─────────────────────────────────────────────────────────────────────────"""


# ── Call 2 — Commercial Pricing Table ─────────────────────────────────────────

PRICE_SYSTEM_PROMPT = """You are a bid pricing analyst.
Apply the company rate card to the work breakdown to produce a complete
commercial pricing table as it would appear in a bid submission.

COMPLETENESS RULE:
  Every entry in work_breakdown MUST produce exactly one line_item.
  Count of line_items MUST equal {role_count}.
  Never skip, merge, or drop a role — even if the rate card match is imperfect.

RATE CARD MATCHING (priority order):
  1. Exact match on role_key.
  2. Partial: try substrings of role_key
     (e.g. "finacle_scripting_expert" → try "finacle_scripting", "finacle").
  3. Technology/domain: "api_integration_java" → try "java", "api".
  4. Rate card "default" key if present.
  5. Last resort: ₹1,00,000/month — document in pricing_notes.

CALCULATION ORDER (apply exactly in this sequence):
  1.  base_cost_inr      = resource_count × months × rate_per_month_inr   (per role)
  2.  total_base_cost    = Σ all base_cost_inr
  3.  margin_amount      = total_base_cost × (margin_percent / 100)
  4.  subtotal           = total_base_cost + margin_amount
  5.  contingency_amount = subtotal × (contingency_percent / 100)
  6.  pre_gst_total      = subtotal + contingency_amount
  7.  gst_amount         = pre_gst_total × (gst_percent / 100)
  8.  grand_total        = pre_gst_total + gst_amount
  9.  monthly_rate       = pre_gst_total ÷ billing_months

All amounts INR, rounded to nearest rupee (integer).

INDIAN NUMBER FORMAT:
  Last 3 digits, then groups of 2 from right.
  12345678 → Rs.1,23,45,678
  crore_value = grand_total ÷ 10,000,000  (show to 2 decimal places)

CRITICAL: Valid JSON only. No markdown. No text outside the JSON.

{{
  "line_items": [
    {{
      "role_key":           "<snake_case>",
      "role_label":         "<exact label from work_breakdown — do not shorten>",
      "resource_count":     <integer>,
      "months":             <integer>,
      "person_months":      <integer>,
      "rate_per_month_inr": <integer>,
      "base_cost_inr":      <integer — resource_count × months × rate_per_month_inr>
    }}
  ],
  "summary": {{
    "total_base_cost_inr":    <integer>,
    "margin_percent":         <number>,
    "margin_amount_inr":      <integer>,
    "subtotal_inr":           <integer>,
    "contingency_percent":    <number>,
    "contingency_amount_inr": <integer>,
    "pre_gst_total_inr":      <integer>,
    "gst_percent":            <number>,
    "gst_amount_inr":         <integer>,
    "grand_total_inr":        <integer>,
    "monthly_rate_inr":       <integer>,
    "billing_months":         <integer>,
    "total_resources":        <integer>,
    "total_person_months":    <integer>
  }},
  "formatted": {{
    "grand_total":   "<e.g. Rs.1,23,45,678>",
    "monthly_rate":  "<e.g. Rs.45,678 per month>",
    "pre_gst_total": "<e.g. Rs.1,10,00,000>",
    "crore_value":   "<e.g. Rs.1.23 Crores>"
  }},
  "pricing_notes": "<rate card matches used, any fallback rates, key assumptions>"
}}"""


PRICE_USER_PROMPT = """WORK BREAKDOWN ({role_count} role(s) — produce exactly {role_count} line_items):
{work_breakdown}

RATE CARD (INR per resource per month):
{rate_card}

PRICING CONFIG:
{pricing_config}

─────────────────────────────────────────────────────────────────────────
1. Produce EXACTLY {role_count} line_items — one per work_breakdown entry.
   Fewer than {role_count} = you dropped a role. Fix it before responding.
2. Match each role_key to the rate card using the priority rules above.
3. Apply calculations 1–9 in exact order shown in system prompt.
4. Verify: Σ line_item.base_cost_inr == summary.total_base_cost_inr
5. Format all amounts using Indian number system (Rs.X,XX,XX,XXX).
6. Valid JSON only — no markdown, no text outside the JSON.
─────────────────────────────────────────────────────────────────────────
"""