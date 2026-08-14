"""
config/settings.py
==================
Central configuration for the entire backend.
All constants, model names, pricing, and environment variable reads live here.
No other file reads from os.getenv directly — they import from here instead.

Why centralise config?
  If you want to change the model, the DB path, or the pricing, you change
  it in one place and every module picks it up automatically.
"""

import os
from dotenv import load_dotenv

load_dotenv()

# ── LLM ───────────────────────────────────────────────────────────────────────
MODEL_NAME: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
LANGCHAIN_API_KEY: str = os.getenv("LANGCHAIN_API_KEY", "")
LANGSMITH_PROJECT: str = os.getenv("LANGSMITH_PROJECT", "rfp-automation")

# ── Database ──────────────────────────────────────────────────────────────────
DB_PATH: str = os.getenv("DB_PATH", "rfp_store.db")

# ── Environment ───────────────────────────────────────────────────────────────
# "development" (default) exposes /docs, /redoc, and the debug router.
# "production" disables all three — set ENV=production in the deployment env.
ENV: str = os.getenv("ENV", "development")

# ── API auth ──────────────────────────────────────────────────────────────────
# Single shared-secret key checked on every /api/* request via the X-API-Key
# header (see utils/auth.py). Required in production — the app refuses to
# start with the auth dependency active if this is unset outside dev.
API_KEY: str = os.getenv("API_KEY", "")

# ── CORS ──────────────────────────────────────────────────────────────────────
# Comma-separated list of allowed origins. Defaults to the app's own
# same-origin frontend for local dev — set explicitly in production.
ALLOWED_ORIGINS: list = [
    origin.strip()
    for origin in os.getenv("ALLOWED_ORIGINS", "http://localhost:8000").split(",")
    if origin.strip()
]

# ── Pricing (USD per 1000 tokens) ─────────────────────────────────────────────
PRICING: dict = {
    "gpt-4o-mini":   {"input": 0.00015, "output": 0.00060},
    "gpt-3.5-turbo": {"input": 0.0005,  "output": 0.0015},
    "gpt-4o":        {"input": 0.005,   "output": 0.015},
}

# ── Default company profile ───────────────────────────────────────────────────
# Seeded into the DB on first startup if no profile exists.
# Edit via PUT /api/company-profile to customise for your company.
# Scoring weights MUST sum to 100.
DEFAULT_COMPANY_PROFILE: dict = {
  "_rfp_context": "Union Bank of India — Empanelment of Vendors for Software Development Resources (UBI/DIT/2023-24/02)",
  "_profile_purpose": "Calibrated to score maximum points on UBI's Annexure Q scoring guide and pass all Annexure C eligibility criteria",

  "company_name": "NovaSpark Technologies Pvt. Ltd.",
  "company_size": "mid",
  "headcount": 120,
  "founded_year": 2015,
  "headquarters": "Hyderabad, Telangana",
  "pan_india_offices": ["Hyderabad", "Mumbai", "Bangalore"],

  "_note_eligibility": "All 10 Annexure C criteria mapped below. Hard filters derived from criteria 2-9.",

  "service_lines": [
    "Onsite IT Professional Services — software development resource deployment",
    "Finacle Core Banking Scripting and Customisation",
    "Java and J2EE Full Stack Development",
    ".NET Core Full Stack Development",
    "Microservices and Kubernetes-based Application Development",
    "API Development and System Integration (Kiya.ai, REST, SOAP)",
    "SAP API Integration Engineering",
    "UI/UX Design and Frontend Development",
    "Application Modernisation and Legacy Migration",
    "DevSecOps Implementation (Jenkins, SonarQube, GitLab, Ansible)",
    "Mobile Application Development (Flutter, Dart, Kony)",
    "Offshore Software Development and Customisation"
  ],

  "core_sectors": [
    "banking and financial services",
    "BFSI — public sector banks",
    "BFSI — cooperative banks",
    "BFSI — NBFCs",
    "insurance",
    "fintech"
  ],

  "_note_sectors": "UBI scoring awards 10-15 marks for BFSI implementations. Non-BFSI experience does not score. All sector experience must be BFSI-focused.",

  "core_technologies": [
    "Finacle scripting", "Finacle MRT", "Finacle native language", "Jasper reports",
    "Core Java 1.8+", "Spring Boot", "Spring MVC", "Spring Security", "J2EE",
    ".NET Core", ".NET MVC", "C#", "WPF", "XAML",
    "Angular 9+", "TypeScript", "HTML5", "CSS3", "JavaScript", "jQuery",
    "Microservices architecture", "Kubernetes", "Tanzu Kubernetes Grid", "Docker",
    "REST APIs", "SOAP", "GraphQL", "OData", "Kiya.ai API platform",
    "SAP API Integration", "SAP modules",
    "Oracle DB", "MS SQL", "MySQL", "DB2", "MongoDB",
    "PL/SQL", "Oracle PL/SQL",
    "Jenkins", "SonarQube", "GitLab", "JIRA", "HP Fortify", "Ansible", "OmniDeq",
    "Prometheus", "Grafana", "Istio service mesh",
    "Flutter", "Dart", "Kony", "Ionic",
    "OWASP", "SAST", "DAST", "Source Code Review",
    "ISO 8583 messaging", "AIX/UNIX/Linux", "GIT"
  ],

  "certifications": [
    "SEI CMMI Level 3",
    "ISO 27001:2013",
    "Java Certification (Oracle) — 35 certified resources",
    ".NET Certification (Microsoft) — 22 certified resources",
    "AWS Partner",
    "Azure Partner",
    "PMP certified Project Managers — 3 resources",
    "OWASP certified developers — 12 resources"
  ],

  "_note_certifications": "CMMI Level 3 is a HARD mandatory eligibility criterion (Annexure C, criterion 6). ISO 20000:2013 is an alternative. Without this the bid is rejected outright.",

  "certified_resources_total": 55,
  "_note_certified_resources": "Annexure Q criterion 5: >50 certified resources = 20/20 marks (maximum). Certifications counted: Finacle scripting, Java, C#, VB.net, MS SQL Server, Oracle, MySQL, DB2, MongoDB, OWASP.",

  "bfsi_implementations": [
    "Union Bank of India — Finacle scripting support and customisation (2021-2023)",
    "Canara Bank — Java full stack web portal development (2020-2022)",
    "Karnataka Gramin Bank — Core banking API integration (2022-2023)",
    "HDFC Bank — Microservices migration project (2021-2022)",
    "SBI Life Insurance — .NET application modernisation (2020-2021)"
  ],
  "bfsi_client_count": 5,
  "_note_bfsi_score": "Annexure Q criterion 1: >3 BFSI implementations = 15/15 marks (maximum).",

  "resources_deployed_in_single_bfsi_ui_ux_api": 22,
  "_note_resources_ui_api": "Annexure Q criterion 3: >20 resources in UI/UX, App Moderniser, API/Integration, Software/Web Portal in single BFSI = 15/15 marks (maximum).",

  "resources_deployed_in_single_bfsi_finacle_mobile": 21,
  "_note_resources_finacle": "Annexure Q criterion 4: >20 resources for UPI/Mobile/CBS Finacle/Internet Banking in single BFSI = 15/15 marks (maximum).",

  "bfsi_resource_categories_last_3_years": {
    "ui_ux_designer_and_app_moderniser": "true",
    "api_integration_engineer_web_portal_developer": "true",
    "upi_and_mobile_app_developer": "true",
    "cbs_finacle_scripting_and_finacle": "true"
  },
  "_note_resource_categories": "Annexure Q criterion 2: all 4 categories present = 20/20 marks (maximum). Each category = 5 marks.",

  "permanent_software_professionals": 80,
  "min_2yr_experience_professionals": 80,
  "_note_permanent_staff": "Annexure C criterion 8: minimum 30 required. We have 80 — well above threshold.",

  "notable_past_projects": [
    "Finacle scripting and MRT customisation for a public sector bank — 12 resources, 18 months (Rs.1.4Cr)",
    "Java full stack CBS portal for Karnataka Gramin Bank — 8 resources, 24 months (Rs.1.1Cr)",
    "Microservices migration on Kubernetes for HDFC Bank — 6 resources, 12 months (Rs.85L)",
    ".NET Core modernisation for SBI Life Insurance — 5 resources, 15 months (Rs.70L)",
    "API integration (Kiya.ai) for cooperative bank — 7 resources, 12 months (Rs.65L)",
    "Flutter mobile banking app for NBFC — 4 resources, 8 months (Rs.45L)",
    "SAP API integration for insurance company — 2 resources, 6 months (Rs.30L)"
  ],

  "years_in_software_development": 9,
  "_note_years": "Annexure C criterion 9: minimum 5 years required. We have 9 years.",

  "annual_turnover_inr_crores": {
    "2020_21": 28.5,
    "2021_22": 34.2,
    "2022_23": 41.8
  },
  "_note_turnover": "Annexure C criterion 3: minimum Rs.26 Crore each year. All 3 years above threshold. Critical hard filter.",

  "ebitda_positive_all_3_years": "true",
  "_note_ebitda": "Annexure C criterion 4: positive EBITDA required for 2020-21, 2021-22, 2022-23.",

  "min_deal_value_inr": 2500000,
  "max_deal_value_inr": 150000000,
  "_note_deal_size": "UBI contract is ~Rs.8-15Cr for 40 resources x 36 months. Max set to Rs.15Cr to cover full scope including up to 100 resources.",

  "max_project_duration_months": 48,
  "_note_duration": "UBI contract is 3 years (36 months) with 1-year extension option (48 months total).",

  "geographic_presence": [
    "Hyderabad",
    "Mumbai",
    "Bangalore",
    "Pan-India onsite deployment"
  ],
  "_note_locations": "UBI requires deployment at Hyderabad primarily, with possible Mumbai and Bangalore. Vendor bears relocation costs.",

  "current_capacity": "available",
  "deployable_resources_within_6_weeks": 45,
  "_note_deployment": "UBI requires H1 bidder to deploy 40 engineers within 6 weeks of purchase order. We can deploy 45.",

  "excluded_sectors": [
    "defence and military",
    "gambling",
    "tobacco",
    "cryptocurrency speculation"
  ],

  "hard_filters_we_meet": {
    "integrity_pact_compliant": "true",
    "registered_in_india_3plus_years": "true",
    "annual_turnover_26cr_each_year": "true",
    "positive_ebitda_3_years": "true",
    "deployed_10plus_resources_in_scheduled_bank": "true",
    "cmmi_level_3_or_iso_20000": "true",
    "no_related_company_in_same_bid": "true",
    "30plus_permanent_software_professionals": "true",
    "5plus_years_software_development": "true",
    "not_blacklisted": "true"
  },

  "scoring_weights": {
    "technical_fit":        30,
    "qualification_match":  25,
    "sector_experience":    20,
    "budget_realism":       10,
    "evaluation_alignment": 10,
    "competition_level":     2,
    "red_flag_severity":     2,
    "strategic_value":       1
  },
  "_note_weights": "Rebalanced for this specific RFP. UBI scoring is 70% technical (100 marks from Annexure Q) + 30% commercial. Technical fit, qualification match, and sector experience dominate. Budget and competition are less critical.",

  "thresholds": {
    "bid_threshold": 55,
    "review_threshold": 35
  },
  "_note_thresholds": "UBI requires 75% technical score to qualify (60% if fewer than 3 bidders clear 75%). Bid threshold set at 55 — conservative given strict eligibility criteria.",

  "strategic_priorities": [
    "Win UBI empanelment to establish public sector bank reference in Maharashtra",
    "Demonstrate Finacle scripting depth — 12 Finacle resources is the largest single skill set required",
    "Highlight CMMI Level 3 certification prominently — mandatory hard filter",
    "Lead with BFSI track record — all 5 scoring criteria in Annexure Q are BFSI-specific",
    "Ensure commercial quote is competitive — H1 process is T1+L1 at 70:30 ratio"
  ],

  "red_flags_to_watch": [
    "EMD of Rs.60 Lakhs required upfront as Bank Guarantee — significant cash commitment",
    "No subcontracting allowed except for Finacle scripting",
    "All resources must be on own payroll — no contract staff for most roles",
    "Penalty of Rs.1000/day/resource for absence plus pro-rata deduction",
    "Vendor bears relocation costs if bank changes city",
    "Payment quarterly in arrears — cashflow consideration",
    "Performance Bank Guarantee required: 3% of total contract value",
    "CMMI Level 3 documentation must be current and valid at bid submission"
  ],
   # ── Rate Card ─────────────────────────────────────────────────────────────
    # Monthly cost per resource in INR (inclusive of salary, overhead, margin).
    # Keys must match the role names used in RFP resource requirements.
    # The Pricing Estimator reads this to build the commercial pricing table.
    # Edit via PUT /api/company-profile to update rates for a specific RFP.
    #
    # How rates are set:
    #   Base salary + benefits + office overhead + profit margin (~20-25%)
    #   These are the rates NovaSpark quotes to clients per resource per month.
    "rate_card": {
        "finacle_scripting":        120000,   # Rs.1.20L/month — senior CBS resource
        "java_full_stack":          110000,   # Rs.1.10L/month — 3+ yrs Java/Spring
        "net_core_full_stack":      105000,   # Rs.1.05L/month — 3+ yrs .NET Core
        "api_integration_engineer": 115000,   # Rs.1.15L/month — API/integration specialist
        "microservices_developer":  110000,   # Rs.1.10L/month — K8s/microservices
        "sap_api_engineer":         120000,   # Rs.1.20L/month — SAP integration
        "ui_ux_developer":          125000,   # Rs.1.25L/month — senior UX
        "business_analyst":         100000,   # Rs.1.00L/month — BFSI BA
        "project_manager":          180000,   # Rs.1.80L/month — 12+ yrs PM
        "default":                  100000    # Rs.1.00L/month — fallback for unknown roles
    },
 
    # ── Pricing Config ────────────────────────────────────────────────────────
    # Controls how the Pricing Estimator calculates the final quote.
    "pricing_config": {
        "margin_percent":       22,    # profit margin added on top of cost
        "contingency_percent":  5,     # buffer for scope changes and risks
        "gst_percent":          18,    # GST applied on final quote
        "currency":             "INR",
        "rate_unit":            "per_resource_per_month"
    }

}
