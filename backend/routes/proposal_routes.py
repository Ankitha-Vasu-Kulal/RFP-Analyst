# """
# routes/proposal_routes.py
# ==========================
# Proposal Generator endpoints.

# Endpoints:
#   POST /api/proposal/{rfp_id}  — generate all 6 proposal sections (6 LLM calls)
#   GET  /api/proposal/{rfp_id}  — fetch stored proposal draft
# """

# import json
# import time

# from fastapi import APIRouter, HTTPException
# from fastapi.responses import JSONResponse, Response

# from agents.proposal_generator import run_proposal_generator
# from database.db import (
#     fetch_rfp, fetch_scorer_input, get_company_profile,
#     fetch_kb_approval, fetch_pricing_approval,
#     store_proposal_draft, fetch_proposal_draft,
#     fetch_gate_decision,
# )
# from utils.docx_exporter import generate_proposal_docx
# from utils.llm import get_callbacks, get_llm
# from utils.tokens import cost_breakdown
# from config.settings import MODEL_NAME

# router = APIRouter()


# @router.post("/proposal/{rfp_id}")
# async def generate_proposal(rfp_id: str):
#     """
#     Generate a complete proposal draft for an RFP.

#     Prerequisites (gates must all be passed in order):
#       Gate 1 — BID decision recorded
#       Gate 2 — KB references approved
#       Gate 3 — Pricing approved

#     Flow:
#       1. Verify all 3 gates are passed
#       2. Fetch all inputs: summary, scorer_input, kb_approvals, pricing
#       3. Run 6-call proposal generator sequentially
#       4. Store all 6 sections in proposal_drafts table
#       5. Return complete proposal

#     This is the most expensive call in the system (~$0.012-0.018).
#     It should only run when the human explicitly clicks Generate Proposal.
#     """
#     start_time = time.time()
#     callbacks  = get_callbacks()
#     llm        = get_llm(callbacks=callbacks)

#     # ── Step 1: Verify RFP exists ─────────────────────────────────────────────
#     rfp_row = fetch_rfp(rfp_id)
#     if not rfp_row:
#         raise HTTPException(404, f"RFP not found: {rfp_id}")
#     if not rfp_row["summary_json"]:
#         raise HTTPException(202, f"RFP {rfp_id} has not been analysed yet.")

#     # ── Step 2: Verify Gate 1 — BID decision ──────────────────────────────────
#     gate1 = fetch_gate_decision(rfp_id, gate=1)
#     if not gate1 or gate1["decision"] != "BID":
#         raise HTTPException(
#             400,
#             "Gate 1 not passed. Record a BID decision before generating a proposal."
#         )

#     # ── Step 3: Verify Gate 2 — KB approved ───────────────────────────────────
#     kb_approval = fetch_kb_approval(rfp_id)
#     if not kb_approval:
#         raise HTTPException(
#             400,
#             "Gate 2 not passed. Approve KB references before generating a proposal."
#         )

#     # ── Step 4: Verify Gate 3 — Pricing approved ──────────────────────────────
#     pricing_approval = fetch_pricing_approval(rfp_id)
#     if not pricing_approval:
#         raise HTTPException(
#             400,
#             "Gate 3 not passed. Approve pricing before generating a proposal."
#         )

#     # ── Step 5: Gather all inputs ─────────────────────────────────────────────
#     summary         = json.loads(rfp_row["summary_json"])
#     scorer_input    = fetch_scorer_input(rfp_id) or {}
#     kb_refs         = kb_approval["approved_refs"]
#     approved_pricing = pricing_approval["approved_pricing"]
#     company_profile  = get_company_profile()

#     # ── Step 6: Run the 6-call proposal generator ─────────────────────────────
#     try:
#         proposal_data, usage = await run_proposal_generator(
#             summary=summary,
#             scorer_input=scorer_input,
#             kb_approvals=kb_refs,
#             pricing_approval=approved_pricing,
#             company_profile=company_profile,
#             llm=llm,
#             callbacks=callbacks,
#         )
#     except Exception as e:
#         raise HTTPException(500, f"Proposal Generator failed: {str(e)}")

#     elapsed = round(time.time() - start_time, 2)

#     # ── Step 7: Store draft ───────────────────────────────────────────────────
#     draft_id = store_proposal_draft(rfp_id, proposal_data)

#     print(
#         f"[PROPOSAL] rfp_id={rfp_id} | "
#         f"sections={len(proposal_data['sections'])} | "
#         f"draft_id={draft_id} | time={elapsed}s"
#     )

#     return JSONResponse({
#         "success":   True,
#         "rfp_id":    rfp_id,
#         "draft_id":  draft_id,
#         "proposal":  proposal_data,
#         "metadata": {
#             "model_used":              MODEL_NAME,
#             "processing_time_seconds": elapsed,
#             "llm_calls":               6,
#             "sections_generated":      len(proposal_data["sections"]),
#             "cost":                    cost_breakdown(
#                 usage["prompt_tokens"],
#                 usage["completion_tokens"]
#             ),
#         }
#     })


# @router.get("/proposal/{rfp_id}")
# def get_proposal_draft(rfp_id: str):
#     """
#     Fetch the most recent proposal draft for an RFP.
#     Returns 404 if not yet generated.
#     """
#     rfp_row = fetch_rfp(rfp_id)
#     if not rfp_row:
#         raise HTTPException(404, f"RFP not found: {rfp_id}")

#     draft = fetch_proposal_draft(rfp_id)
#     if not draft:
#         raise HTTPException(
#             404,
#             f"No proposal draft for {rfp_id}. "
#             f"Run POST /api/proposal/{rfp_id} to generate one."
#         )

#     return JSONResponse({
#         "rfp_id":     rfp_id,
#         "draft_id":   draft["draft_id"],
#         "created_at": draft["created_at"],
#         "proposal":   draft["draft"],
#     })


# @router.get("/proposal/{rfp_id}/export")
# def export_proposal_docx(rfp_id: str):
#     """
#     Export the proposal draft as a .docx file.

#     Returns a Word document with:
#       - Cover page (RFP title, client, vendor, date)
#       - Table of contents
#       - All 6 sections with formatting
#       - Pricing table rendered as a Word table
#       - Header with vendor name, footer with page numbers

#     Prerequisites: Proposal must be generated first via POST /api/proposal/{rfp_id}
#     """
#     rfp_row = fetch_rfp(rfp_id)
#     if not rfp_row:
#         raise HTTPException(404, f"RFP not found: {rfp_id}")

#     draft = fetch_proposal_draft(rfp_id)
#     if not draft:
#         raise HTTPException(
#             404,
#             f"No proposal draft found for {rfp_id}. "
#             f"Generate one first via POST /api/proposal/{rfp_id}."
#         )

#     # Get RFP title and client name for the cover page
#     summary = json.loads(rfp_row["summary_json"]) if rfp_row["summary_json"] else {}
#     po = summary.get("project_overview", {})
#     rfp_title   = po.get("title", "Software Development Resource Empanelment")
#     client_name = po.get("issuing_organization", "Union Bank of India")

#     company_profile = get_company_profile()
#     vendor_name     = company_profile.get("company_name", "NovaSpark Technologies Pvt. Ltd.")

#     sections = draft["draft"].get("sections", [])

#     try:
#         docx_bytes = generate_proposal_docx(
#             sections=sections,
#             rfp_title=rfp_title,
#             client_name=client_name,
#             vendor_name=vendor_name,
#         )
#     except Exception as e:
#         raise HTTPException(500, f"DOCX generation failed: {str(e)}")

#     filename = f"proposal_{rfp_id[:8]}_{client_name.replace(' ', '_')[:20]}.docx"

#     return Response(
#         content=docx_bytes,
#         media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
#         headers={"Content-Disposition": f'attachment; filename="{filename}"'}
#     )

# """
# routes/proposal_routes.py
# ==========================
# Proposal Generator endpoints.

# Endpoints:
#   POST /api/proposal/{rfp_id}  — generate all 6 proposal sections (6 LLM calls)
#   GET  /api/proposal/{rfp_id}  — fetch stored proposal draft
# """

# import json
# import time

# from fastapi import APIRouter, HTTPException
# from fastapi.responses import JSONResponse, Response

# from agents.proposal_generator import run_proposal_generator
# from database.db import (
#     fetch_rfp, fetch_scorer_input, get_company_profile,
#     fetch_kb_approval, fetch_pricing_approval,
#     store_proposal_draft, fetch_proposal_draft,
#     fetch_gate_decision,
# )
# from utils.docx_exporter import generate_proposal_docx
# from utils.llm import get_callbacks, get_llm
# from utils.tokens import cost_breakdown
# from config.settings import MODEL_NAME

# router = APIRouter()


# @router.post("/proposal/{rfp_id}")
# async def generate_proposal(rfp_id: str):
#     """
#     Generate a complete proposal draft for an RFP.

#     Prerequisites (gates must all be passed in order):
#       Gate 1 — BID decision recorded
#       Gate 2 — KB references approved
#       Gate 3 — Pricing approved

#     Flow:
#       1. Verify all 3 gates are passed
#       2. Fetch all inputs: summary, scorer_input, kb_approvals, pricing
#       3. Run 6-call proposal generator sequentially
#       4. Store all 6 sections in proposal_drafts table
#       5. Return complete proposal

#     This is the most expensive call in the system (~$0.012-0.018).
#     It should only run when the human explicitly clicks Generate Proposal.
#     """
#     start_time = time.time()
#     callbacks  = get_callbacks()
#     llm        = get_llm(callbacks=callbacks)

#     # ── Step 1: Verify RFP exists ─────────────────────────────────────────────
#     rfp_row = fetch_rfp(rfp_id)
#     if not rfp_row:
#         raise HTTPException(404, f"RFP not found: {rfp_id}")
#     if not rfp_row["summary_json"]:
#         raise HTTPException(202, f"RFP {rfp_id} has not been analysed yet.")

#     # ── Step 2: Verify Gate 1 — BID decision ──────────────────────────────────
#     gate1 = fetch_gate_decision(rfp_id, gate=1)
#     if not gate1 or gate1["decision"] != "BID":
#         raise HTTPException(
#             400,
#             "Gate 1 not passed. Record a BID decision before generating a proposal."
#         )

#     # ── Step 3: Verify Gate 2 — KB approved ───────────────────────────────────
#     kb_approval = fetch_kb_approval(rfp_id)
#     if not kb_approval:
#         raise HTTPException(
#             400,
#             "Gate 2 not passed. Approve KB references before generating a proposal."
#         )

#     # ── Step 4: Verify Gate 3 — Pricing approved ──────────────────────────────
#     pricing_approval = fetch_pricing_approval(rfp_id)
#     if not pricing_approval:
#         raise HTTPException(
#             400,
#             "Gate 3 not passed. Approve pricing before generating a proposal."
#         )

#     # ── Step 5: Gather all inputs ─────────────────────────────────────────────
#     summary         = json.loads(rfp_row["summary_json"])
#     scorer_input    = fetch_scorer_input(rfp_id) or {}
#     kb_refs         = kb_approval["approved_refs"]
#     approved_pricing = pricing_approval["approved_pricing"]
#     company_profile  = get_company_profile()

#     # ── Step 6: Run the 6-call proposal generator ─────────────────────────────
#     try:
#         proposal_data, usage = await run_proposal_generator(
#             summary=summary,
#             scorer_input=scorer_input,
#             kb_approvals=kb_refs,
#             pricing_approval=approved_pricing,
#             company_profile=company_profile,
#             llm=llm,
#             callbacks=callbacks,
#         )
#     except Exception as e:
#         raise HTTPException(500, f"Proposal Generator failed: {str(e)}")

#     elapsed = round(time.time() - start_time, 2)

#     # ── Step 7: Store draft ───────────────────────────────────────────────────
#     draft_id = store_proposal_draft(rfp_id, proposal_data)

#     print(
#         f"[PROPOSAL] rfp_id={rfp_id} | "
#         f"sections={len(proposal_data['sections'])} | "
#         f"draft_id={draft_id} | time={elapsed}s"
#     )

#     return JSONResponse({
#         "success":   True,
#         "rfp_id":    rfp_id,
#         "draft_id":  draft_id,
#         "proposal":  proposal_data,
#         "metadata": {
#             "model_used":              MODEL_NAME,
#             "processing_time_seconds": elapsed,
#             "llm_calls":               6,
#             "sections_generated":      len(proposal_data["sections"]),
#             "cost":                    cost_breakdown(
#                 usage["prompt_tokens"],
#                 usage["completion_tokens"]
#             ),
#         }
#     })


# @router.get("/proposal/{rfp_id}")
# def get_proposal_draft(rfp_id: str):
#     """
#     Fetch the most recent proposal draft for an RFP.
#     Returns 404 if not yet generated.
#     """
#     rfp_row = fetch_rfp(rfp_id)
#     if not rfp_row:
#         raise HTTPException(404, f"RFP not found: {rfp_id}")

#     draft = fetch_proposal_draft(rfp_id)
#     if not draft:
#         raise HTTPException(
#             404,
#             f"No proposal draft for {rfp_id}. "
#             f"Run POST /api/proposal/{rfp_id} to generate one."
#         )

#     return JSONResponse({
#         "rfp_id":     rfp_id,
#         "draft_id":   draft["draft_id"],
#         "created_at": draft["created_at"],
#         "proposal":   draft["draft"],
#     })


# @router.get("/proposal/{rfp_id}/export")
# def export_proposal_docx(rfp_id: str):
#     """
#     Export the proposal draft as a .docx file.

#     Returns a Word document with:
#       - Cover page (RFP title, client, vendor, date)
#       - Table of contents
#       - All 6 sections with formatting
#       - Pricing table rendered as a Word table
#       - Header with vendor name, footer with page numbers

#     Prerequisites: Proposal must be generated first via POST /api/proposal/{rfp_id}
#     """
#     rfp_row = fetch_rfp(rfp_id)
#     if not rfp_row:
#         raise HTTPException(404, f"RFP not found: {rfp_id}")

#     draft = fetch_proposal_draft(rfp_id)
#     if not draft:
#         raise HTTPException(
#             404,
#             f"No proposal draft found for {rfp_id}. "
#             f"Generate one first via POST /api/proposal/{rfp_id}."
#         )

#     # Get RFP title and client name for the cover page
#     summary = json.loads(rfp_row["summary_json"]) if rfp_row["summary_json"] else {}
#     po = summary.get("project_overview", {})
#     rfp_title   = po.get("title", "Software Development Resource Empanelment")
#     client_name = po.get("issuing_organization", "Union Bank of India")

#     company_profile = get_company_profile()
#     vendor_name     = company_profile.get("company_name", "NovaSpark Technologies Pvt. Ltd.")

#     sections = draft["draft"].get("sections", [])

#     try:
#         docx_bytes = generate_proposal_docx(
#             sections=sections,
#             rfp_title=rfp_title,
#             client_name=client_name,
#             vendor_name=vendor_name,
#         )
#     except Exception as e:
#         raise HTTPException(500, f"DOCX generation failed: {str(e)}")

#     filename = f"proposal_{rfp_id[:8]}_{client_name.replace(' ', '_')[:20]}.docx"

#     return Response(
#         content=docx_bytes,
#         media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
#         headers={"Content-Disposition": f'attachment; filename="{filename}"'}
#     )


# @router.post("/proposal/{rfp_id}/section/{section_number}")
# async def redo_proposal_section(rfp_id: str, section_number: int):
#     """
#     Regenerate a single proposal section.

#     Runs just 1 LLM call for the specified section number (1-6).
#     Returns the new section content without touching the other 5 sections.

#     Called when human clicks ↻ Redo on a specific section.
#     """
#     start_time = time.time()
#     callbacks  = get_callbacks()
#     llm        = get_llm(callbacks=callbacks)

#     if section_number < 1 or section_number > 6:
#         raise HTTPException(400, "section_number must be between 1 and 6")

#     # Gather all inputs (same as full generation)
#     rfp_row = fetch_rfp(rfp_id)
#     if not rfp_row:
#         raise HTTPException(404, f"RFP not found: {rfp_id}")

#     kb_approval      = fetch_kb_approval(rfp_id)
#     pricing_approval = fetch_pricing_approval(rfp_id)
#     summary          = json.loads(rfp_row["summary_json"])
#     scorer_input     = fetch_scorer_input(rfp_id) or {}
#     kb_refs          = kb_approval["approved_refs"] if kb_approval else []
#     approved_pricing = pricing_approval["approved_pricing"] if pricing_approval else {}
#     company_profile  = get_company_profile()

#     # Run only the requested section
#     from agents.proposal_generator import (
#         run_proposal_generator, _fmt_past_projects, _fmt_pricing_table, _call
#     )
#     from prompts.proposal_prompts import (
#         EXEC_SUMMARY_SYSTEM,   EXEC_SUMMARY_USER,
#         UNDERSTANDING_SYSTEM,  UNDERSTANDING_USER,
#         SOLUTION_SYSTEM,       SOLUTION_USER,
#         DELIVERY_SYSTEM,       DELIVERY_USER,
#         VALUE_ADDS_SYSTEM,     VALUE_ADDS_USER,
#         PRICING_SYSTEM,        PRICING_USER,
#     )

#     po            = summary.get("project_overview", {})
#     ct            = summary.get("commercial_terms", {})
#     sw            = summary.get("scope_of_work", {})
#     certs         = company_profile.get("certifications", [])
#     client_name   = po.get("issuing_organization", "the client")
#     contract_dur  = ct.get("contract_duration", "3 years")
#     payment_terms = ct.get("payment_terms", "quarterly in arrears")
#     past_projects = _fmt_past_projects(kb_refs)
#     pricing_text  = _fmt_pricing_table(approved_pricing)
#     tech_reqs     = "\n".join(scorer_input.get("technical_requirements", []))
#     resource_reqs = "\n".join(scorer_input.get("resource_requirements", []))
#     deploy_locs   = ", ".join(scorer_input.get("deployment_locations", []))
#     win_themes    = summary.get("win_themes", [])

#     section_map = {
#         1: (EXEC_SUMMARY_SYSTEM, EXEC_SUMMARY_USER, {
#             "opportunity": f"Client: {client_name}\nProject: {po.get('title','')}\nDescription: {po.get('brief_description','')}\nContract: {contract_dur}",
#             "vendor_profile": f"Company: {company_profile.get('company_name','')}\nCertifications: {', '.join(certs[:5])}",
#             "past_projects": past_projects,
#         }),
#         2: (UNDERSTANDING_SYSTEM, UNDERSTANDING_USER, {
#             "scorer_input": json.dumps(scorer_input, indent=2)[:3000],
#             "summary": json.dumps(summary, indent=2)[:2000],
#         }),
#         3: (SOLUTION_SYSTEM, SOLUTION_USER, {
#             "technical_requirements": tech_reqs,
#             "past_projects": past_projects,
#             "vendor_capabilities": f"Certifications: {', '.join(certs)}\nTechnologies: {', '.join(company_profile.get('core_technologies',[])[:15])}",
#         }),
#         4: (DELIVERY_SYSTEM, DELIVERY_USER, {
#             "resource_requirements": resource_reqs,
#             "deployment_locations": deploy_locs,
#             "contract_period": contract_dur,
#             "vendor_team": f"Headcount: {company_profile.get('headcount',120)}\nCertifications: {', '.join(certs[:6])}",
#             "past_projects": past_projects,
#         }),
#         5: (VALUE_ADDS_SYSTEM, VALUE_ADDS_USER, {
#             "client_context": f"Client: {client_name}",
#             "vendor_strengths": f"Certifications: {', '.join(certs)}",
#             "past_outcomes": "\n".join([f"- {r.get('project_name','')}: {r.get('why_relevant','')[:150]}" for r in kb_refs[:3]]) or "Strong BFSI delivery.",
#             "win_themes": "\n".join(win_themes[:5]),
#         }),
#         6: (PRICING_SYSTEM, PRICING_USER, {
#             "approved_pricing": pricing_text,
#             "client_name": client_name,
#             "contract_period": contract_dur,
#             "payment_terms": payment_terms,
#         }),
#     }

#     section_titles = {
#         1: "Executive Summary",
#         2: "Understanding of the Requirement",
#         3: "Solution",
#         4: "Delivery Approach",
#         5: "Other Value Adds",
#         6: "Pricing",
#     }

#     system, user, inputs = section_map[section_number]

#     try:
#         content_text, usage = await _call(system, user, inputs, llm, callbacks)
#     except Exception as e:
#         raise HTTPException(500, f"Section redo failed: {str(e)}")

#     elapsed = round(time.time() - start_time, 2)

#     return JSONResponse({
#         "success":        True,
#         "rfp_id":         rfp_id,
#         "section_number": section_number,
#         "title":          section_titles[section_number],
#         "content":        content_text,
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

"""
routes/proposal_routes.py
==========================
Proposal Generator endpoints.

CHANGES:
  - Redo endpoint now passes required_sections to prompts (same as full gen)
  - Redo endpoint imports _strip_markdown to clean single-section output
  - Section count in metadata reflects dynamic sections
  - GET error message is human-readable (no raw API path)
"""

import json
import time

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse, Response

from agents.proposal_generator import (
    run_proposal_generator,
    _fmt_past_projects,
    _fmt_pricing_table,
    _strip_markdown,
    _call,
)
from database.db import (
    fetch_rfp, fetch_scorer_input, get_company_profile,
    fetch_kb_approval, fetch_pricing_approval,
    store_proposal_draft, fetch_proposal_draft,
    fetch_gate_decision,
)
from utils.docx_exporter import generate_proposal_docx
from utils.llm import get_callbacks, get_llm
from utils.tokens import cost_breakdown
from config.settings import MODEL_NAME

router = APIRouter()


@router.post("/proposal/{rfp_id}")
async def generate_proposal(rfp_id: str):
    """
    Generate a complete proposal draft for an RFP.

    Prerequisites (all 3 gates must be passed):
      Gate 1 — BID decision recorded
      Gate 2 — KB references approved (or skipped with reason)
      Gate 3 — Pricing approved

    Generates standard 6 sections plus any additional sections required
    by the RFP's submission_requirements.required_sections field.
    All output is markdown-stripped before storage.
    """
    start_time = time.time()
    callbacks  = get_callbacks()
    llm        = get_llm(callbacks=callbacks)

    rfp_row = fetch_rfp(rfp_id)
    if not rfp_row:
        raise HTTPException(404, f"RFP not found: {rfp_id}")
    if not rfp_row["summary_json"]:
        raise HTTPException(202, "This RFP has not been analysed yet.")

    gate1 = fetch_gate_decision(rfp_id, gate=1)
    if not gate1 or gate1["decision"] != "BID":
        raise HTTPException(
            400,
            "A BID decision must be recorded before generating a proposal. "
            "Use the BID button in the scoring panel."
        )

    kb_approval = fetch_kb_approval(rfp_id)
    if not kb_approval:
        raise HTTPException(
            400,
            "KB references must be reviewed before generating a proposal. "
            "Approve or skip the KB Matcher step first."
        )

    pricing_approval = fetch_pricing_approval(rfp_id)
    if not pricing_approval:
        raise HTTPException(
            400,
            "Pricing must be approved before generating a proposal. "
            "Review and approve the pricing estimate first."
        )

    summary          = json.loads(rfp_row["summary_json"])
    scorer_input     = fetch_scorer_input(rfp_id) or {}
    kb_refs          = kb_approval["approved_refs"]
    approved_pricing = pricing_approval["approved_pricing"]
    company_profile  = get_company_profile()

    try:
        proposal_data, usage = await run_proposal_generator(
            summary=summary,
            scorer_input=scorer_input,
            kb_approvals=kb_refs,
            pricing_approval=approved_pricing,
            company_profile=company_profile,
            llm=llm,
            callbacks=callbacks,
        )
    except Exception as e:
        raise HTTPException(500, f"Proposal generation failed: {str(e)}")

    elapsed  = round(time.time() - start_time, 2)
    draft_id = store_proposal_draft(rfp_id, proposal_data)

    print(
        f"[PROPOSAL] rfp_id={rfp_id} | "
        f"sections={len(proposal_data['sections'])} | "
        f"draft_id={draft_id} | time={elapsed}s"
    )

    return JSONResponse({
        "success":  True,
        "rfp_id":   rfp_id,
        "draft_id": draft_id,
        "proposal": proposal_data,
        "metadata": {
            "model_used":              MODEL_NAME,
            "processing_time_seconds": elapsed,
            "llm_calls":               len(proposal_data["sections"]),
            "sections_generated":      len(proposal_data["sections"]),
            "cost": cost_breakdown(
                usage["prompt_tokens"],
                usage["completion_tokens"],
            ),
        },
    })


@router.get("/proposal/{rfp_id}")
def get_proposal_draft(rfp_id: str):
    """Fetch the most recent proposal draft for an RFP."""
    rfp_row = fetch_rfp(rfp_id)
    if not rfp_row:
        raise HTTPException(404, f"RFP not found: {rfp_id}")

    draft = fetch_proposal_draft(rfp_id)
    if not draft:
        raise HTTPException(
            404,
            "No proposal has been generated for this RFP yet. "
            "Use the Generate Proposal button to create one."
        )

    return JSONResponse({
        "rfp_id":     rfp_id,
        "draft_id":   draft["draft_id"],
        "created_at": draft["created_at"],
        "proposal":   draft["draft"],
    })


@router.get("/proposal/{rfp_id}/export")
def export_proposal_docx(rfp_id: str):
    """Export the proposal draft as a .docx file."""
    rfp_row = fetch_rfp(rfp_id)
    if not rfp_row:
        raise HTTPException(404, f"RFP not found: {rfp_id}")

    draft = fetch_proposal_draft(rfp_id)
    if not draft:
        raise HTTPException(
            404,
            "No proposal draft found. Generate one first using the Generate Proposal button."
        )

    summary     = json.loads(rfp_row["summary_json"]) if rfp_row["summary_json"] else {}
    po          = summary.get("project_overview", {})
    rfp_title   = po.get("title", "Software Development Resource Empanelment")
    client_name = po.get("issuing_organization", "Client")

    company_profile = get_company_profile()
    vendor_name     = company_profile.get("company_name", "NovaSpark Technologies Pvt. Ltd.")
    sections        = draft["draft"].get("sections", [])

    try:
        docx_bytes = generate_proposal_docx(
            sections=sections,
            rfp_title=rfp_title,
            client_name=client_name,
            vendor_name=vendor_name,
        )
    except Exception as e:
        raise HTTPException(500, f"Document export failed: {str(e)}")

    filename = f"proposal_{rfp_id[:8]}_{client_name.replace(' ', '_')[:20]}.docx"

    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/proposal/{rfp_id}/section/{section_number}")
async def redo_proposal_section(rfp_id: str, section_number: int):
    """
    Regenerate a single proposal section (1 LLM call).
    Output is markdown-stripped before returning.
    """
    start_time = time.time()
    callbacks  = get_callbacks()
    llm        = get_llm(callbacks=callbacks)

    if section_number < 1 or section_number > 12:
        raise HTTPException(400, "section_number must be between 1 and 12")

    rfp_row = fetch_rfp(rfp_id)
    if not rfp_row:
        raise HTTPException(404, f"RFP not found: {rfp_id}")

    kb_approval      = fetch_kb_approval(rfp_id)
    pricing_approval = fetch_pricing_approval(rfp_id)
    summary          = json.loads(rfp_row["summary_json"])
    scorer_input     = fetch_scorer_input(rfp_id) or {}
    kb_refs          = kb_approval["approved_refs"] if kb_approval else []
    approved_pricing = pricing_approval["approved_pricing"] if pricing_approval else {}
    company_profile  = get_company_profile()

    # Rebuild shared variables (same logic as run_proposal_generator)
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
    past_projects = _fmt_past_projects(kb_refs)
    pricing_text  = _fmt_pricing_table(approved_pricing)
    tech_reqs     = ("\n".join(scorer_input.get("technical_requirements", []))
                     or "\n".join(tech.get("mandatory", [])))
    resource_reqs = ("\n".join(scorer_input.get("resource_requirements", []))
                     or json.dumps(sw.get("deliverables", [])))
    deploy_locs   = (", ".join(scorer_input.get("deployment_locations", []))
                     or "Primary office of the client")
    required_sections_text = (
        "\n".join(f"- {s}" for s in sr.get("required_sections", []))
        or "Standard proposal sections apply."
    )

    from prompts.proposal_prompts import (
        EXEC_SUMMARY_SYSTEM,   EXEC_SUMMARY_USER,
        UNDERSTANDING_SYSTEM,  UNDERSTANDING_USER,
        SOLUTION_SYSTEM,       SOLUTION_USER,
        DELIVERY_SYSTEM,       DELIVERY_USER,
        VALUE_ADDS_SYSTEM,     VALUE_ADDS_USER,
        PRICING_SYSTEM,        PRICING_USER,
        DYNAMIC_SECTION_SYSTEM, DYNAMIC_SECTION_USER,
    )

    opportunity = (
        f"Client: {client_name}\nProject: {po.get('title', '')}\n"
        f"Description: {po.get('brief_description', '')}\nContract: {contract_dur}\n"
        f"Budget: {ct.get('budget_range', 'Rate contract')}"
    )
    vendor_profile_text = (
        f"Company: {company_profile.get('company_name', '')}\n"
        f"Headcount: {company_profile.get('headcount', 120)}\n"
        f"Certifications: {', '.join(certs[:5])}\n"
        f"Core sectors: {', '.join(company_profile.get('core_sectors', ['BFSI'])[:3])}"
    )
    vendor_caps = (
        f"Certifications: {', '.join(certs)}\n"
        f"Technologies: {', '.join(company_profile.get('core_technologies', [])[:15])}"
    )
    vendor_team = (
        f"Total headcount: {company_profile.get('headcount', 120)}\n"
        f"Certifications: {', '.join(certs[:6])}"
    )

    real_refs    = [r for r in kb_refs if not r.get("__kb_skipped__")]
    past_outcomes = "\n".join([
        f"- {ref.get('project_name', '')}: {ref.get('why_relevant', '')[:150]}"
        for ref in real_refs[:3] if ref.get("why_relevant")
    ]) or "Strong BFSI delivery track record."

    client_context = f"Client: {client_name}"
    vendor_strengths = (
        f"Certifications: {', '.join(certs)}\n"
        f"Technologies: {', '.join(company_profile.get('core_technologies', [])[:10])}"
    )

    section_map = {
        1: (EXEC_SUMMARY_SYSTEM,  EXEC_SUMMARY_USER,  {
            "opportunity": opportunity, "vendor_profile": vendor_profile_text,
            "past_projects": past_projects,
        }),
        2: (UNDERSTANDING_SYSTEM, UNDERSTANDING_USER, {
            "scorer_input": json.dumps(scorer_input, indent=2)[:3000],
            "summary": json.dumps(summary, indent=2)[:2000],
            "required_sections": required_sections_text,
        }),
        3: (SOLUTION_SYSTEM,      SOLUTION_USER,      {
            "technical_requirements": tech_reqs,
            "past_projects": past_projects,
            "vendor_capabilities": vendor_caps,
            "required_sections": required_sections_text,
        }),
        4: (DELIVERY_SYSTEM,      DELIVERY_USER,      {
            "resource_requirements": resource_reqs,
            "deployment_locations": deploy_locs,
            "contract_period": contract_dur,
            "vendor_team": vendor_team,
            "past_projects": past_projects,
        }),
        5: (VALUE_ADDS_SYSTEM,    VALUE_ADDS_USER,    {
            "client_context": client_context,
            "vendor_strengths": vendor_strengths,
            "past_outcomes": past_outcomes,
            "win_themes": "\n".join(win_themes[:5]),
        }),
        6: (PRICING_SYSTEM,       PRICING_USER,       {
            "approved_pricing": pricing_text,
            "client_name": client_name,
            "contract_period": contract_dur,
            "payment_terms": payment_terms,
        }),
    }

    section_titles = {
        1: "Executive Summary",
        2: "Understanding of the Requirement",
        3: "Solution",
        4: "Delivery Approach",
        5: "Other Value Adds",
        6: "Pricing",
    }

    if section_number in section_map:
        system, user, inputs = section_map[section_number]
        title = section_titles[section_number]
    else:
        # Dynamic section — look up title from stored draft
        draft = fetch_proposal_draft(rfp_id)
        dynamic_sec = next(
            (s for s in (draft["draft"]["sections"] if draft else [])
             if s["section_number"] == section_number),
            None,
        )
        if not dynamic_sec:
            raise HTTPException(404, f"Section {section_number} not found in this proposal.")
        title  = dynamic_sec["title"]
        system = DYNAMIC_SECTION_SYSTEM
        user   = DYNAMIC_SECTION_USER
        inputs = {
            "section_name":   title,
            "client_context": client_context,
            "vendor_profile": vendor_profile_text,
            "past_projects":  past_projects,
            "rfp_summary":    json.dumps(summary, indent=2)[:2000],
        }

    try:
        content_text, usage = await _call(system, user, inputs, llm, callbacks)
    except Exception as e:
        raise HTTPException(500, f"Section regeneration failed: {str(e)}")

    elapsed = round(time.time() - start_time, 2)

    return JSONResponse({
        "success":        True,
        "rfp_id":         rfp_id,
        "section_number": section_number,
        "title":          title,
        "content":        content_text,   # already markdown-stripped by _call()
        "metadata": {
            "model_used":              MODEL_NAME,
            "processing_time_seconds": elapsed,
            "llm_calls":               1,
            "cost": cost_breakdown(usage["prompt_tokens"], usage["completion_tokens"]),
        },
    })