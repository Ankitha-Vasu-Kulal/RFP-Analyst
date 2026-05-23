# """
# utils/llm.py
# =============
# Factory functions for creating LLM instances and LangSmith callbacks.

# Centralising LLM creation means:
#   - Every agent and function uses the same configuration
#   - If you swap models, you change it in one place
#   - LangSmith tracing is set up consistently everywhere
# """

# import os
# from langchain_openai import ChatOpenAI

# from config.settings import (
#     OPENAI_API_KEY, LANGCHAIN_API_KEY,
#     LANGSMITH_PROJECT, MODEL_NAME
# )


# def get_callbacks() -> list:
#     """
#     Return LangSmith tracer if LANGCHAIN_API_KEY is configured.
#     Returns an empty list if not — all LLM calls still work, just no tracing.
#     """
#     if not LANGCHAIN_API_KEY:
#         return []

#     os.environ["LANGCHAIN_API_KEY"]    = LANGCHAIN_API_KEY
#     os.environ["LANGCHAIN_TRACING_V2"] = "true"
#     os.environ["LANGCHAIN_PROJECT"]    = LANGSMITH_PROJECT


# def get_llm(model: str = MODEL_NAME, callbacks: list = None) -> ChatOpenAI:
#     """
#     Create and return a configured ChatOpenAI instance.

#     temperature=0: deterministic output for structured extraction.
#       We never want the model to be creative when extracting requirements
#       or producing JSON — we want exactly what was written.

#     max_retries=2: automatically retries on transient API failures
#       (rate limits, timeouts) before raising an exception.
#     """
#     if not OPENAI_API_KEY:
#         raise ValueError("OPENAI_API_KEY not configured in .env")

#     return ChatOpenAI(
#         model=model,
#         temperature=0,
#         openai_api_key=OPENAI_API_KEY,
#         callbacks=callbacks or [],
#         max_retries=2,
#     )

"""
utils/llm.py
=============
Factory functions for creating LLM instances and LangSmith callbacks.

Centralising LLM creation means:
  - Every agent and function uses the same configuration
  - If you swap models, you change it in one place
  - LangSmith tracing is set up consistently everywhere
"""

import os
from langchain_openai import ChatOpenAI

from config.settings import (
    OPENAI_API_KEY, LANGCHAIN_API_KEY,
    LANGSMITH_PROJECT, MODEL_NAME
)


def get_callbacks() -> list:
    """
    Return LangSmith tracer if LANGCHAIN_API_KEY is configured.
    Returns an empty list if not — all LLM calls still work, just no tracing.
    """
    if not LANGCHAIN_API_KEY:
        return []

    os.environ["LANGCHAIN_API_KEY"]    = LANGCHAIN_API_KEY
    os.environ["LANGCHAIN_TRACING_V2"] = "true"
    os.environ["LANGCHAIN_PROJECT"]    = LANGSMITH_PROJECT


def get_llm(model: str = MODEL_NAME, callbacks: list = None) -> ChatOpenAI:
    """
    Create and return a configured ChatOpenAI instance.

    temperature=0: deterministic output for structured extraction.
      We never want the model to be creative when extracting requirements
      or producing JSON — we want exactly what was written.

    max_retries=2: automatically retries on transient API failures
      (rate limits, timeouts) before raising an exception.
    """
    if not OPENAI_API_KEY:
        raise ValueError("OPENAI_API_KEY not configured in .env")

    return ChatOpenAI(
        model=model,
        temperature=0,
        max_tokens=8000,             # enough for combined summary+scorer_input JSON
        model_kwargs={"seed": 42},   # forces truly deterministic output
        openai_api_key=OPENAI_API_KEY,
        callbacks=callbacks or [],
        max_retries=2,
    )