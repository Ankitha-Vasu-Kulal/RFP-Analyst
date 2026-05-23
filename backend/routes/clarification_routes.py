"""
routes/clarification_routes.py
================================
Clarification Question Generator endpoints.

Endpoints:
  GET    /api/clarify/{rfp_id}          — generate and return questions for an RFP
  GET    /api/clarify/{rfp_id}/stored   — return previously generated questions
  DELETE /api/clarify/{rfp_id}          — clear questions for an RFP
"""

import json
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from database.db import (
    fetch_rfp,
    store_clarification_questions,
    fetch_clarification_questions,
)
from functions.clarification_generator import generate_clarification_questions

router = APIRouter()


@router.get("/clarify/{rfp_id}")
def generate_questions(rfp_id: str):
    """
    Scan the RFP summary for missing fields and return clarification questions.

    Flow:
      1. Fetch RFP summary from DB
      2. Run rule-based gap scanner
      3. Store questions in DB
      4. Return questions grouped by priority

    No LLM call — instant, zero cost.
    Questions are predefined per field and mapped to proposal sections.

    Re-running this endpoint regenerates questions fresh — useful if the
    summary was updated or the company profile changed.
    """
    # Fetch summary
    rfp_row = fetch_rfp(rfp_id)
    if not rfp_row:
        raise HTTPException(404, f"RFP not found: {rfp_id}")
    if not rfp_row["summary_json"]:
        raise HTTPException(202, f"RFP {rfp_id} has not been analysed yet.")

    summary = json.loads(rfp_row["summary_json"])

    # Generate questions
    questions = generate_clarification_questions(summary)

    # Store in DB
    store_clarification_questions(rfp_id, questions)

    # Count by priority
    priority_counts = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    for q in questions:
        p = q.get("priority", "MEDIUM")
        priority_counts[p] = priority_counts.get(p, 0) + 1

    # Count by proposal section
    section_counts = {}
    for q in questions:
        sec = q.get("proposal_section", "Other")
        section_counts[sec] = section_counts.get(sec, 0) + 1

    return JSONResponse({
        "rfp_id":          rfp_id,
        "total_questions": len(questions),
        "priority_counts": priority_counts,
        "section_counts":  section_counts,
        "questions":       questions,
        "tip": (
            "Send HIGH priority questions to the issuer before writing the proposal. "
            "Answers to these questions are needed to complete the proposal sections."
        ) if questions else "No gaps found — summary is complete."
    })


@router.get("/clarify/{rfp_id}/stored")
def get_stored_questions(rfp_id: str):
    """
    Return previously generated questions without re-running the scanner.
    Use this to display questions that were already generated.
    Returns 404 if questions have not been generated yet.
    """
    rfp_row = fetch_rfp(rfp_id)
    if not rfp_row:
        raise HTTPException(404, f"RFP not found: {rfp_id}")

    questions = fetch_clarification_questions(rfp_id)
    if not questions:
        raise HTTPException(
            404,
            f"No questions generated for {rfp_id} yet. "
            f"Run GET /api/clarify/{rfp_id} first."
        )

    return JSONResponse({
        "rfp_id":          rfp_id,
        "total_questions": len(questions),
        "questions":       questions,
    })


@router.delete("/clarify/{rfp_id}")
def clear_questions(rfp_id: str):
    """
    Clear all stored questions for an RFP.
    Useful if you want to regenerate questions after updating the summary.
    """
    store_clarification_questions(rfp_id, [])
    return JSONResponse({
        "success": True,
        "rfp_id":  rfp_id,
        "message": "Questions cleared. Run GET /api/clarify/{rfp_id} to regenerate."
    })