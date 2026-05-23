# """
# agents/rfp_analyser.py
# =======================
# RFP Analyser Agent — 3-call map-reduce pipeline.

# Responsibility:
#   Takes raw document text and produces a structured 12-section JSON summary.

# Pipeline:
#   Call 1 (parallel) — extract info from first half
#   Call 2 (parallel) — extract info from second half
#   Call 3            — merge both into validated JSON

# Why 2 chunks?
#   A 50-100 page RFP is ~25,000-50,000 tokens.
#   GPT-4o-mini supports 128k tokens per call.
#   Each half fits comfortably with room to spare.
#   Result: always exactly 3 LLM calls regardless of document size.
# """

# import asyncio
# import json
# import re
# import tempfile
# import os

# from fastapi import UploadFile
# from langchain_openai import ChatOpenAI
# from langchain_core.prompts import ChatPromptTemplate
# from langchain_community.document_loaders import PyPDFLoader

# from prompts.analyser_prompts import (
#     CHUNK_SYSTEM_PROMPT, CHUNK_USER_PROMPT,
#     FINAL_SYSTEM_PROMPT, FINAL_USER_PROMPT
# )
# from config.settings import MODEL_NAME
# from utils.tokens import count_tokens


# def split_into_two_chunks(text: str) -> tuple:
#     """
#     Split document into exactly 2 halves at a clean paragraph boundary.

#     Steps:
#       1. Find the exact midpoint character.
#       2. Walk backwards to nearest double newline (paragraph break).
#       3. Fallback to single newline, then hard midpoint cut.

#     Why paragraph boundary?
#       Avoids cutting a sentence in half which confuses the LLM and causes
#       it to report incomplete requirements from the cut section.
#     """
#     mid = len(text) // 2
#     split_point = text.rfind("\n\n", 0, mid)
#     if split_point == -1:
#         split_point = text.rfind("\n", 0, mid)
#     if split_point == -1:
#         split_point = mid
#     return text[:split_point].strip(), text[split_point:].strip()


# async def extract_text_from_file(upload_file: UploadFile) -> str:
#     """
#     Read an uploaded PDF or TXT file and return full plain text.

#     PDFs are written to a temp file because PyPDFLoader requires a file
#     path on disk — it cannot read from bytes in memory.
#     The temp file is always deleted in the finally block.
#     """
#     content = await upload_file.read()
#     suffix  = ".pdf" if upload_file.filename.endswith(".pdf") else ".txt"

#     with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
#         tmp.write(content)
#         tmp_path = tmp.name

#     try:
#         if suffix == ".pdf":
#             pages = PyPDFLoader(tmp_path).load()
#             text  = "\n\n".join(p.page_content for p in pages)
#         else:
#             with open(tmp_path, "r", encoding="utf-8", errors="ignore") as f:
#                 text = f.read()
#     finally:
#         os.unlink(tmp_path)

#     return text


# async def map_chunk(chunk: str, llm, callbacks: list) -> tuple:
#     """
#     Map phase: send one document half to the LLM.
#     Returns (plain_text_extraction, usage_dict).
#     Async so both halves run simultaneously via asyncio.gather.
#     """
#     prompt = ChatPromptTemplate.from_messages([
#         ("system", CHUNK_SYSTEM_PROMPT),
#         ("human",  CHUNK_USER_PROMPT),
#     ])
#     response = await (prompt | llm).ainvoke(
#         {"chunk": chunk},
#         config={"callbacks": callbacks}
#     )
#     usage = response.response_metadata.get("token_usage", {})
#     return response.content, {
#         "prompt_tokens":     usage.get("prompt_tokens",     count_tokens(chunk)),
#         "completion_tokens": usage.get("completion_tokens", count_tokens(response.content)),
#     }


# def parse_llm_json(raw: str) -> dict:
#     """
#     Parse LLM output into a dict.
#     Handles markdown code fences the model sometimes adds despite instructions.
#     Falls back to regex extraction as a last resort.
#     """
#     clean = raw.strip()
#     if clean.startswith("```"):
#         clean = clean.split("```")[1]
#         if clean.startswith("json"):
#             clean = clean[4:]
#         clean = clean.strip()
#     try:
#         return json.loads(clean)
#     except json.JSONDecodeError:
#         match = re.search(r'\{.*\}', raw, re.DOTALL)
#         if match:
#             return json.loads(match.group())
#         raise


# async def run_analyser(rfp_text: str, llm: ChatOpenAI,
#                        callbacks: list) -> tuple:
#     """
#     Run the full 3-call analyser pipeline on raw document text.

#     Returns: (summary_dict, total_input_tokens, total_output_tokens)

#     Called by: POST /api/summarize route handler
#     """
#     # Step 1 — Split
#     chunk1, chunk2 = split_into_two_chunks(rfp_text)

#     # Step 2 — Map both halves in parallel (calls 1 & 2)
#     (summary1, usage1), (summary2, usage2) = await asyncio.gather(
#         map_chunk(chunk1, llm, callbacks),
#         map_chunk(chunk2, llm, callbacks),
#     )

#     total_input  = usage1["prompt_tokens"]     + usage2["prompt_tokens"]
#     total_output = usage1["completion_tokens"] + usage2["completion_tokens"]

#     # Step 3 — Reduce into structured JSON (call 3)
#     combined = (
#         "=== FIRST HALF OF DOCUMENT ===\n\n" + summary1 +
#         "\n\n=== SECOND HALF OF DOCUMENT ===\n\n" + summary2
#     )
#     final_prompt = ChatPromptTemplate.from_messages([
#         ("system", FINAL_SYSTEM_PROMPT),
#         ("human",  FINAL_USER_PROMPT),
#     ])
#     final_response = await (final_prompt | llm).ainvoke(
#         {"rfp_content": combined},
#         config={"callbacks": callbacks}
#     )

#     raw_output   = final_response.content
#     final_usage  = final_response.response_metadata.get("token_usage", {})
#     total_input  += final_usage.get("prompt_tokens",     count_tokens(combined))
#     total_output += final_usage.get("completion_tokens", count_tokens(raw_output))

#     summary_data = parse_llm_json(raw_output)

#     return summary_data, total_input, total_output

# """
# agents/rfp_analyser.py
# =======================
# RFP Analyser Agent — 3-call map-reduce pipeline.

# Responsibility:
#   Takes raw document text and produces a structured 12-section JSON summary.

# Pipeline:
#   Call 1 (parallel) — extract info from first half
#   Call 2 (parallel) — extract info from second half
#   Call 3            — merge both into validated JSON

# Why 2 chunks?
#   A 50-100 page RFP is ~25,000-50,000 tokens.
#   GPT-4o-mini supports 128k tokens per call.
#   Each half fits comfortably with room to spare.
#   Result: always exactly 3 LLM calls regardless of document size.
# """

# import asyncio
# import json
# import re
# import tempfile
# import os

# from fastapi import UploadFile
# from langchain_openai import ChatOpenAI
# from langchain_core.prompts import ChatPromptTemplate
# from langchain_community.document_loaders import PyPDFLoader

# from prompts.analyser_prompts import (
#     CHUNK_SYSTEM_PROMPT, CHUNK_USER_PROMPT,
#     FINAL_SYSTEM_PROMPT, FINAL_USER_PROMPT
# )
# from config.settings import MODEL_NAME
# from utils.tokens import count_tokens


# def split_into_two_chunks(text: str) -> tuple:
#     """
#     Split document into exactly 2 halves at a clean paragraph boundary.

#     Steps:
#       1. Find the exact midpoint character.
#       2. Walk backwards to nearest double newline (paragraph break).
#       3. Fallback to single newline, then hard midpoint cut.

#     Why paragraph boundary?
#       Avoids cutting a sentence in half which confuses the LLM and causes
#       it to report incomplete requirements from the cut section.
#     """
#     mid = len(text) // 2
#     split_point = text.rfind("\n\n", 0, mid)
#     if split_point == -1:
#         split_point = text.rfind("\n", 0, mid)
#     if split_point == -1:
#         split_point = mid
#     return text[:split_point].strip(), text[split_point:].strip()


# async def extract_text_from_file(upload_file: UploadFile) -> str:
#     """
#     Read an uploaded PDF or TXT file and return full plain text.

#     PDFs are written to a temp file because PyPDFLoader requires a file
#     path on disk — it cannot read from bytes in memory.
#     The temp file is always deleted in the finally block.
#     """
#     content = await upload_file.read()
#     suffix  = ".pdf" if upload_file.filename.endswith(".pdf") else ".txt"

#     with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
#         tmp.write(content)
#         tmp_path = tmp.name

#     try:
#         if suffix == ".pdf":
#             pages = PyPDFLoader(tmp_path).load()
#             text  = "\n\n".join(p.page_content for p in pages)
#         else:
#             with open(tmp_path, "r", encoding="utf-8", errors="ignore") as f:
#                 text = f.read()
#     finally:
#         os.unlink(tmp_path)

#     return text


# async def map_chunk(chunk: str, llm, callbacks: list) -> tuple:
#     """
#     Map phase: send one document half to the LLM.
#     Returns (plain_text_extraction, usage_dict).
#     Async so both halves run simultaneously via asyncio.gather.
#     """
#     prompt = ChatPromptTemplate.from_messages([
#         ("system", CHUNK_SYSTEM_PROMPT),
#         ("human",  CHUNK_USER_PROMPT),
#     ])
#     response = await (prompt | llm).ainvoke(
#         {"chunk": chunk},
#         config={"callbacks": callbacks}
#     )
#     usage = response.response_metadata.get("token_usage", {})
#     return response.content, {
#         "prompt_tokens":     usage.get("prompt_tokens",     count_tokens(chunk)),
#         "completion_tokens": usage.get("completion_tokens", count_tokens(response.content)),
#     }


# def parse_llm_json(raw: str) -> dict:
#     """
#     Parse LLM output into a dict.
#     Handles markdown code fences the model sometimes adds despite instructions.
#     Falls back to regex extraction as a last resort.
#     """
#     clean = raw.strip()
#     if clean.startswith("```"):
#         clean = clean.split("```")[1]
#         if clean.startswith("json"):
#             clean = clean[4:]
#         clean = clean.strip()
#     try:
#         return json.loads(clean)
#     except json.JSONDecodeError:
#         match = re.search(r'\{.*\}', raw, re.DOTALL)
#         if match:
#             return json.loads(match.group())
#         raise


# async def run_analyser(rfp_text: str, llm: ChatOpenAI,
#                        callbacks: list) -> tuple:
#     """
#     Run the full 3-call analyser pipeline on raw document text.

#     Returns: (summary_dict, scorer_input_dict, total_input_tokens, total_output_tokens)

#     Call 3 now produces TWO outputs in one response:
#       summary_dict      — human-readable digest for the UI
#       scorer_input_dict — verbatim extracted clauses for the bid scorer

#     Called by: POST /api/summarize route handler
#     """
#     # Step 1 — Split
#     chunk1, chunk2 = split_into_two_chunks(rfp_text)

#     # Step 2 — Map both halves in parallel (calls 1 & 2)
#     (summary1, usage1), (summary2, usage2) = await asyncio.gather(
#         map_chunk(chunk1, llm, callbacks),
#         map_chunk(chunk2, llm, callbacks),
#     )

#     total_input  = usage1["prompt_tokens"]     + usage2["prompt_tokens"]
#     total_output = usage1["completion_tokens"] + usage2["completion_tokens"]

#     # Step 3 — Reduce into TWO structured JSONs (call 3)
#     # The prompt asks for {"summary": {...}, "scorer_input": {...}}
#     # in a single response — no extra LLM call needed.
#     combined = (
#         "=== FIRST HALF OF DOCUMENT ===\n\n" + summary1 +
#         "\n\n=== SECOND HALF OF DOCUMENT ===\n\n" + summary2
#     )
#     final_prompt = ChatPromptTemplate.from_messages([
#         ("system", FINAL_SYSTEM_PROMPT),
#         ("human",  FINAL_USER_PROMPT),
#     ])
#     final_response = await (final_prompt | llm).ainvoke(
#         {"rfp_content": combined},
#         config={"callbacks": callbacks}
#     )

#     raw_output   = final_response.content
#     final_usage  = final_response.response_metadata.get("token_usage", {})
#     total_input  += final_usage.get("prompt_tokens",     count_tokens(combined))
#     total_output += final_usage.get("completion_tokens", count_tokens(raw_output))

#     # Parse the combined response — expects {"summary": {...}, "scorer_input": {...}}
#     combined_output = parse_llm_json(raw_output)

#     # Split into two separate dicts
#     # Fallback: if model returns old single-JSON format, treat whole thing as summary
#     if "summary" in combined_output and "scorer_input" in combined_output:
#         summary_data      = combined_output["summary"]
#         scorer_input_data = combined_output["scorer_input"]
#     else:
#         # Backward compatibility — old format returned summary fields directly
#         summary_data      = combined_output
#         scorer_input_data = {}

#     return summary_data, scorer_input_data, total_input, total_output

"""
agents/rfp_analyser.py
=======================
RFP Analyser Agent — 3-call map-reduce pipeline.

Responsibility:
  Takes raw document text and produces a structured 12-section JSON summary.

Pipeline:
  Call 1 (parallel) — extract info from first half
  Call 2 (parallel) — extract info from second half
  Call 3            — merge both into validated JSON

Why 2 chunks?
  A 50-100 page RFP is ~25,000-50,000 tokens.
  GPT-4o-mini supports 128k tokens per call.
  Each half fits comfortably with room to spare.
  Result: always exactly 3 LLM calls regardless of document size.
"""

import asyncio
import json
import re
import tempfile
import os

from fastapi import UploadFile
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_community.document_loaders import PyPDFLoader

from prompts.analyser_prompts import (
    CHUNK_SYSTEM_PROMPT, CHUNK_USER_PROMPT,
    FINAL_SYSTEM_PROMPT, FINAL_USER_PROMPT
)
from config.settings import MODEL_NAME
from utils.tokens import count_tokens


def split_into_two_chunks(text: str) -> tuple:
    """
    Split document into exactly 2 halves at a clean paragraph boundary.

    Steps:
      1. Find the exact midpoint character.
      2. Walk backwards to nearest double newline (paragraph break).
      3. Fallback to single newline, then hard midpoint cut.

    Why paragraph boundary?
      Avoids cutting a sentence in half which confuses the LLM and causes
      it to report incomplete requirements from the cut section.
    """
    mid = len(text) // 2
    split_point = text.rfind("\n\n", 0, mid)
    if split_point == -1:
        split_point = text.rfind("\n", 0, mid)
    if split_point == -1:
        split_point = mid
    return text[:split_point].strip(), text[split_point:].strip()


async def extract_text_from_file(upload_file: UploadFile) -> str:
    """
    Read an uploaded PDF or TXT file and return full plain text.

    PDFs are written to a temp file because PyPDFLoader requires a file
    path on disk — it cannot read from bytes in memory.
    The temp file is always deleted in the finally block.
    """
    content = await upload_file.read()
    suffix  = ".pdf" if upload_file.filename.endswith(".pdf") else ".txt"

    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(content)
        tmp_path = tmp.name

    try:
        if suffix == ".pdf":
            pages = PyPDFLoader(tmp_path).load()
            text  = "\n\n".join(p.page_content for p in pages)
        else:
            with open(tmp_path, "r", encoding="utf-8", errors="ignore") as f:
                text = f.read()
    finally:
        os.unlink(tmp_path)

    return text


async def map_chunk(chunk: str, llm, callbacks: list) -> tuple:
    """
    Map phase: send one document half to the LLM.
    Returns (plain_text_extraction, usage_dict).
    Async so both halves run simultaneously via asyncio.gather.
    """
    prompt = ChatPromptTemplate.from_messages([
        ("system", CHUNK_SYSTEM_PROMPT),
        ("human",  CHUNK_USER_PROMPT),
    ])
    response = await (prompt | llm).ainvoke(
        {"chunk": chunk},
        config={"callbacks": callbacks}
    )
    usage = response.response_metadata.get("token_usage", {})
    return response.content, {
        "prompt_tokens":     usage.get("prompt_tokens",     count_tokens(chunk)),
        "completion_tokens": usage.get("completion_tokens", count_tokens(response.content)),
    }


def parse_llm_json(raw: str) -> dict:
    """
    Parse LLM output into a dict.
    Handles markdown code fences, extra preamble text, and nested JSON.
    Falls back to regex extraction as a last resort.
    """
    clean = raw.strip()

    # Strip markdown code fences
    if "```" in clean:
        parts = clean.split("```")
        for part in parts:
            part = part.strip()
            if part.startswith("json"):
                part = part[4:].strip()
            if part.startswith("{"):
                clean = part
                break

    # Try direct parse first
    try:
        return json.loads(clean)
    except json.JSONDecodeError:
        pass

    # Find the outermost { } block — handles preamble text before JSON
    match = re.search(r'\{.*\}', raw, re.DOTALL)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass

    raise ValueError(f"Could not parse LLM response as JSON. First 200 chars: {raw[:200]}")


async def run_analyser(rfp_text: str, llm: ChatOpenAI,
                       callbacks: list) -> tuple:
    """
    Run the full 3-call analyser pipeline on raw document text.

    Returns: (summary_dict, scorer_input_dict, total_input_tokens, total_output_tokens)

    Call 3 now produces TWO outputs in one response:
      summary_dict      — human-readable digest for the UI
      scorer_input_dict — verbatim extracted clauses for the bid scorer

    Called by: POST /api/summarize route handler
    """
    # Step 1 — Split
    chunk1, chunk2 = split_into_two_chunks(rfp_text)

    # Step 2 — Map both halves in parallel (calls 1 & 2)
    (summary1, usage1), (summary2, usage2) = await asyncio.gather(
        map_chunk(chunk1, llm, callbacks),
        map_chunk(chunk2, llm, callbacks),
    )

    total_input  = usage1["prompt_tokens"]     + usage2["prompt_tokens"]
    total_output = usage1["completion_tokens"] + usage2["completion_tokens"]

    # Step 3 — Reduce into TWO structured JSONs (call 3)
    # The prompt asks for {"summary": {...}, "scorer_input": {...}}
    # in a single response — no extra LLM call needed.
    combined = (
        "=== FIRST HALF OF DOCUMENT ===\n\n" + summary1 +
        "\n\n=== SECOND HALF OF DOCUMENT ===\n\n" + summary2
    )
    final_prompt = ChatPromptTemplate.from_messages([
        ("system", FINAL_SYSTEM_PROMPT),
        ("human",  FINAL_USER_PROMPT),
    ])
    final_response = await (final_prompt | llm).ainvoke(
        {"rfp_content": combined},
        config={"callbacks": callbacks}
    )

    raw_output   = final_response.content
    final_usage  = final_response.response_metadata.get("token_usage", {})
    total_input  += final_usage.get("prompt_tokens",     count_tokens(combined))
    total_output += final_usage.get("completion_tokens", count_tokens(raw_output))

    # Parse the combined response — expects {"summary": {...}, "scorer_input": {...}}
    try:
        combined_output = parse_llm_json(raw_output)
    except Exception as parse_err:
        # Surface exact LLM output in the error so we can debug
        raise ValueError(
            f"Call 3 JSON parse failed: {parse_err}. "
            f"Raw output (first 500 chars): {raw_output[:500]}"
        )

    # Split into two separate dicts
    # Three cases handled:
    #   1. New format:  {"summary": {...}, "scorer_input": {...}}  ← expected
    #   2. Old format:  {"project_overview": ..., "key_dates": ...} ← backward compat
    #   3. Partial:     {"summary": {...}} but no scorer_input       ← graceful fallback

    has_summary      = "summary" in combined_output
    has_scorer_input = "scorer_input" in combined_output

    if has_summary and has_scorer_input:
        # Case 1 — new format, everything present
        summary_data      = combined_output["summary"]
        scorer_input_data = combined_output["scorer_input"]
        print(f"[ANALYSER] Call 3 produced both summary and scorer_input")

    elif has_summary and not has_scorer_input:
        # Case 3 — summary present but scorer_input missing (truncated output)
        summary_data      = combined_output["summary"]
        scorer_input_data = {}
        print(f"[ANALYSER] Warning: scorer_input missing from Call 3 output — will fallback to summary for scoring")

    else:
        # Case 2 — old format, treat whole response as summary
        summary_data      = combined_output
        scorer_input_data = {}
        print(f"[ANALYSER] Old format detected — no scorer_input available")

    return summary_data, scorer_input_data, total_input, total_output