"""
main.py
========
RFP Automation Backend — entry point.

This file only does three things:
  1. Creates the FastAPI app
  2. Registers all routers
  3. Runs startup initialisation (DB tables + default profile)

All business logic lives in the respective modules:
  agents/     — multi-step LLM pipelines (RFP Analyser, KB Matcher, etc.)
  functions/  — single LLM calls (Scorer, Clarification Q Gen, etc.)
  routes/     — HTTP endpoint definitions
  database/   — all SQLite operations
  prompts/    — all LLM prompt strings
  config/     — environment variables and constants
  utils/      — shared utilities (token counting, LLM factory)

Run with:
  uvicorn main:app --reload --port 8000

API docs (auto-generated, dev only):
  http://localhost:8000/docs
"""

import os
from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from database.db import init_db, migrate_db, seed_default_profile
from routes.analyser_routes  import router as analyser_router
from routes.scorer_routes    import router as scorer_router
from routes.debug_routes     import router as debug_router, health_router
from routes.decision_routes  import router as decision_router
from routes.kb_routes        import router as kb_router
from routes.clarification_routes import router as clarification_router
from routes.pricing_routes       import router as pricing_router
from routes.proposal_routes      import router as proposal_router
from config.settings import DB_PATH, ENV, ALLOWED_ORIGINS
from utils.auth import verify_api_key

# ── App ───────────────────────────────────────────────────────────────────────
# /docs and /redoc are disabled in production — they'd otherwise expose the
# full API surface (including request/response schemas) with no auth wall,
# since FastAPI serves them outside the router dependency system.
app = FastAPI(
    title="RFP Automation API",
    version="3.0.0",
    description=(
        "AI-powered RFP response automation. "
        "Analyses RFP documents, scores bid opportunities, "
        "and generates full proposal drafts."
    ),
    docs_url=None if ENV == "production" else "/docs",
    redoc_url=None if ENV == "production" else "/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ───────────────────────────────────────────────────────────────────
# All routes are prefixed with /api so they're easy to proxy in production.
# Every router requires X-API-Key auth (see utils/auth.py) except
# health_router — liveness checks must work with no secret configured.
_auth = [Depends(verify_api_key)]

app.include_router(health_router,   prefix="/api", tags=["Health"])
app.include_router(analyser_router, prefix="/api", tags=["RFP Analyser"], dependencies=_auth)
app.include_router(scorer_router,   prefix="/api", tags=["Win/No-Bid Scorer"], dependencies=_auth)
app.include_router(decision_router,  prefix="/api", tags=["Gate Decisions"], dependencies=_auth)
app.include_router(kb_router,         prefix="/api", tags=["Knowledge Base"], dependencies=_auth)
app.include_router(clarification_router, prefix="/api", tags=["Clarification Questions"], dependencies=_auth)
app.include_router(pricing_router,        prefix="/api", tags=["Pricing Estimator"], dependencies=_auth)
app.include_router(proposal_router,       prefix="/api", tags=["Proposal Generator"], dependencies=_auth)

# Debug router exposes raw stored RFP text — dev-only, never mounted in production.
if ENV != "production":
    app.include_router(debug_router, prefix="/api", tags=["Debug"], dependencies=_auth)


# ── Frontend ─────────────────────────────────────────────────────────────────
# Serves the frontend HTML from ../frontend/index.html
# Open http://localhost:8000 instead of opening the file directly.
# This avoids the CORS null-origin problem caused by file:// URLs.

FRONTEND_PATH = os.path.join(os.path.dirname(__file__), "..", "frontend")

if os.path.exists(FRONTEND_PATH):
    app.mount("/static", StaticFiles(directory=FRONTEND_PATH), name="static")

    @app.get("/", include_in_schema=False)
    def serve_frontend():
        return FileResponse(os.path.join(FRONTEND_PATH, "index.html"))


# ── Startup ───────────────────────────────────────────────────────────────────
@app.on_event("startup")
def on_startup():
    """
    Runs once when the server starts, before accepting requests.
    Safe to call on every restart — all operations are idempotent.
    """
    init_db()
    migrate_db()           # adds any missing tables to existing DB
    seed_default_profile()
    print(f"[STARTUP] RFP Automation API v3.0.0 ready (env={ENV})")
    print(f"[STARTUP] Database: {os.path.abspath(DB_PATH)}")
    if ENV != "production":
        print(f"[STARTUP] Docs:     http://localhost:8000/docs")


# ── Dev runner ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
