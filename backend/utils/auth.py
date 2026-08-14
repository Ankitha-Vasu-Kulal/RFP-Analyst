"""
utils/auth.py
==============
Shared-secret API key authentication for all /api routes.

Checked via the X-API-Key header against config.settings.API_KEY using a
timing-safe comparison. Applied as a FastAPI dependency on each router in
main.py — not globally, so unauthenticated endpoints (health check) can
opt out by simply not depending on it.
"""

import secrets

from fastapi import Header, HTTPException

from config.settings import API_KEY, ENV


def verify_api_key(x_api_key: str = Header(default="")) -> None:
    """
    FastAPI dependency — raises 401 if the request's X-API-Key header does
    not match the configured API_KEY.

    In development with no API_KEY configured, auth is skipped so the app
    stays easy to run locally. In production, an unset API_KEY is a
    misconfiguration and every request is rejected rather than silently
    allowed through.
    """
    if not API_KEY:
        if ENV == "production":
            raise HTTPException(
                500,
                "Server misconfiguration: API_KEY is not set in production.",
            )
        return

    if not secrets.compare_digest(x_api_key, API_KEY):
        raise HTTPException(401, "Missing or invalid API key")
