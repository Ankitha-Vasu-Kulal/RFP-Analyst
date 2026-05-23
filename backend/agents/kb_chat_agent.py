# """
# agents/kb_chat_agent.py
# ========================
# KB Refinement Chat Agent — single LLM call per human message.

# Responsibility:
#   Allows the human to refine the KB Matcher results through natural language.
#   Each message from the human is processed by this agent which reads:
#     - The current list of KB matches
#     - The conversation history
#     - The human's latest message
#   And returns an updated list of matches with optional notes.

# Supported operations (understood from natural language):
#   - Remove a project     "remove project 2" / "that NBFC one is not relevant"
#   - Add a note           "for project 1, highlight the Finacle scripting work"
#   - Re-search KB         "find something related to public sector banks"
#   - Explain relevance    "why is project 3 relevant?"
#   - Re-rank              "sort these by Finacle experience"
#   - Keep all             "these look good, approve all"

# Why single LLM call per message?
#   The KB search (FAISS) is deterministic — we do it once upfront.
#   The agent's job is to interpret the human's instruction and
#   manipulate the existing match list accordingly.
#   One call per message keeps cost minimal (~$0.001 per exchange).

# Called by: POST /api/kb/chat/{rfp_id}
# """

# import json
# from langchain_openai import ChatOpenAI
# from langchain_core.prompts import ChatPromptTemplate
# from agents.rfp_analyser import parse_llm_json


# KB_CHAT_SYSTEM = """You are a bid proposal assistant helping a vendor team
# refine their Knowledge Base reference matches for an RFP.

# You will receive:
# 1. The current list of KB matches (past projects found relevant to the RFP)
# 2. The conversation history so far
# 3. The human's latest message

# Your job is to process the human's instruction and return:
# 1. An updated list of matches
# 2. A conversational reply explaining what you did

# Supported operations:
# - REMOVE: Remove a match the human says is not relevant
# - NOTE: Add a note/highlight instruction to a specific match
# - EXPLAIN: Explain why a match is relevant (add explanation to reply)
# - SEARCH: If human asks to find something specific, note it in reply
#            (actual KB search happens separately — flag it with search_query)
# - RERANK: Reorder matches based on human's criteria
# - KEEP: Keep all matches as-is (human is satisfied)

# CRITICAL: Respond ONLY with a valid JSON object. No markdown, no preamble.

# Return this exact structure:
# {{
#   "updated_matches": [
#     {{
#       "rank": <integer>,
#       "project_name": "<string>",
#       "client": "<string>",
#       "sector": "<string>",
#       "technologies": "<string>",
#       "relevance_score": <integer>,
#       "why_relevant": "<string>",
#       "key_overlap": ["<string>"],
#       "human_note": "<string or empty — human's instruction for this match>",
#       "included": <true or false — false means human removed it>
#     }}
#   ],
#   "reply": "<conversational response explaining what you did>",
#   "search_query": "<string or null — if human asked to find something new>",
#   "action_taken": "<REMOVE|NOTE|EXPLAIN|SEARCH|RERANK|KEEP|MIXED>"
# }}

# Important:
# - Preserve all match fields from the input — only modify what the human asked
# - When removing, set included=false rather than deleting the item
# - Rank numbers should be reassigned sequentially for included=true items
# - Be conversational and helpful in the reply field"""

# KB_CHAT_USER = """CURRENT KB MATCHES:
# {current_matches}

# CONVERSATION HISTORY:
# {history}

# HUMAN MESSAGE:
# {human_message}

# Process this instruction and return the updated matches."""


# async def run_kb_chat(
#     current_matches: list,
#     human_message: str,
#     history: list,
#     llm: ChatOpenAI,
#     callbacks: list,
# ) -> dict:
#     """
#     Process one human message in the KB refinement chat.

#     Args:
#       current_matches: current list of match dicts
#       human_message:   latest message from the human
#       history:         list of {"role": "human/assistant", "content": "..."}
#       llm:             configured ChatOpenAI instance
#       callbacks:       LangSmith tracer list

#     Returns dict with:
#       updated_matches  — modified match list
#       reply            — agent's conversational response
#       search_query     — if agent needs KB re-search (None otherwise)
#       action_taken     — what operation was performed

#     Called by: POST /api/kb/chat/{rfp_id}
#     """
#     # Format history for prompt
#     history_text = "\n".join([
#         f"{msg['role'].upper()}: {msg['content']}"
#         for msg in history[-6:]  # last 6 turns to keep context manageable
#     ]) if history else "No previous messages."

#     prompt = ChatPromptTemplate.from_messages([
#         ("system", KB_CHAT_SYSTEM),
#         ("human",  KB_CHAT_USER),
#     ])

#     response = await (prompt | llm).ainvoke(
#         {
#             "current_matches": json.dumps(current_matches, indent=2),
#             "history":         history_text,
#             "human_message":   human_message,
#         },
#         config={"callbacks": callbacks}
#     )

#     result = parse_llm_json(response.content)

#     print(f"[KB CHAT] action={result.get('action_taken')} | "
#           f"matches={len(result.get('updated_matches', []))} | "
#           f"search_query={result.get('search_query')}")

#     return result

"""
agents/kb_chat_agent.py
========================
KB Refinement Chat Agent — single LLM call per human message.

Responsibility:
  Allows the human to refine the KB Matcher results through natural language.
  Each message from the human is processed by this agent which reads:
    - The current list of KB matches
    - The conversation history
    - The human's latest message
  And returns an updated list of matches with optional notes.

Supported operations (understood from natural language):
  - Remove a project     "remove project 2" / "that NBFC one is not relevant"
  - Add a note           "for project 1, highlight the Finacle scripting work"
  - Re-search KB         "find something related to public sector banks"
  - Explain relevance    "why is project 3 relevant?"
  - Re-rank              "sort these by Finacle experience"
  - Keep all             "these look good, approve all"

HALLUCINATION FIX (applied):
  - System prompt explicitly forbids adding projects not in the current match list
  - Post-response validation ensures updated_matches only contains project_names
    that existed in the input current_matches list
  - search_query is allowed (frontend handles the actual re-search) but the agent
    must not add fabricated projects to updated_matches as a result

Why single LLM call per message?
  The KB search (FAISS) is deterministic — we do it once upfront.
  The agent's job is to interpret the human's instruction and
  manipulate the existing match list accordingly.
  One call per message keeps cost minimal (~$0.001 per exchange).

Called by: POST /api/kb/chat/{rfp_id}
"""

import json
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from agents.rfp_analyser import parse_llm_json


KB_CHAT_SYSTEM = """You are a bid proposal assistant helping a vendor team
refine their Knowledge Base reference matches for an RFP.

You will receive:
1. The current list of KB matches (past projects already retrieved from the vector DB)
2. The conversation history so far
3. The human's latest message

CRITICAL RULES — violating these makes your output invalid:
- You MUST NOT add, invent, or suggest any project that is not already present in the
  current KB matches list. The list is the complete allowlist.
- When the human asks to "find" or "search for" something new, set search_query in your
  response so the frontend can trigger a real vector DB search — but do NOT add any
  fabricated project to updated_matches yourself.
- project_name, client, sector, and technologies in updated_matches must be copied
  exactly from the input matches — do not rename or alter them.
- You may only set included=false to remove a project, add a human_note, or reorder.
  You cannot add new rows.

Supported operations:
- REMOVE: Set included=false on a match the human says is not relevant
- NOTE: Add a human_note/highlight instruction to a specific match
- EXPLAIN: Explain why a match is relevant (put explanation in reply field only)
- SEARCH: If human asks to find something new, set search_query (actual search happens
          separately in the frontend — do NOT add fabricated matches)
- RERANK: Reorder matches based on human's criteria (re-assign rank numbers)
- KEEP: Keep all matches as-is (human is satisfied)

CRITICAL: Respond ONLY with a valid JSON object. No markdown, no preamble.

Return this exact structure:
{{
  "updated_matches": [
    {{
      "candidate_id": "<copied from input — do not change>",
      "rank": <integer>,
      "project_name": "<copied exactly from input>",
      "client": "<copied exactly from input>",
      "sector": "<copied exactly from input>",
      "technologies": "<copied exactly from input>",
      "relevance_score": <integer copied from input>,
      "why_relevant": "<copied from input>",
      "key_overlap": ["<copied from input>"],
      "human_note": "<string or empty — human's instruction for this match>",
      "included": <true or false — false means human removed it>
    }}
  ],
  "reply": "<conversational response explaining what you did>",
  "search_query": "<string or null — only set if human explicitly asked to find something new>",
  "action_taken": "<REMOVE|NOTE|EXPLAIN|SEARCH|RERANK|KEEP|MIXED>"
}}

Important:
- Every item in updated_matches must have come from the input current_matches
- Rank numbers should be reassigned sequentially for included=true items
- Be conversational and helpful in the reply field
- If you cannot help without inventing data, say so honestly in the reply"""

KB_CHAT_USER = """CURRENT KB MATCHES (these are the ONLY projects you may work with):
{current_matches}

CONVERSATION HISTORY:
{history}

HUMAN MESSAGE:
{human_message}

Process this instruction. Remember: only modify the existing matches, never add new ones."""


async def run_kb_chat(
    current_matches: list,
    human_message: str,
    history: list,
    llm: ChatOpenAI,
    callbacks: list,
) -> dict:
    """
    Process one human message in the KB refinement chat.

    Args:
      current_matches: current list of match dicts (from KB Matcher or prior chat turn)
      human_message:   latest message from the human
      history:         list of {"role": "human/assistant", "content": "..."}
      llm:             configured ChatOpenAI instance
      callbacks:       LangSmith tracer list

    Returns dict with:
      updated_matches  — modified match list (only contains projects from input)
      reply            — agent's conversational response
      search_query     — if agent needs KB re-search (None otherwise)
      action_taken     — what operation was performed

    Called by: POST /api/kb/chat/{rfp_id}
    """
    # Build allowlist from input so we can validate output
    # Use candidate_id if present, fall back to project_name as identifier
    valid_identifiers = set()
    for m in current_matches:
        if m.get("candidate_id"):
            valid_identifiers.add(m["candidate_id"])
        if m.get("project_name"):
            valid_identifiers.add(m["project_name"])

    # Format history for prompt
    history_text = "\n".join([
        f"{msg['role'].upper()}: {msg['content']}"
        for msg in history[-6:]  # last 6 turns to keep context manageable
    ]) if history else "No previous messages."

    prompt = ChatPromptTemplate.from_messages([
        ("system", KB_CHAT_SYSTEM),
        ("human",  KB_CHAT_USER),
    ])

    response = await (prompt | llm).ainvoke(
        {
            "current_matches": json.dumps(current_matches, indent=2),
            "history":         history_text,
            "human_message":   human_message,
        },
        config={"callbacks": callbacks}
    )

    result = parse_llm_json(response.content)

    # ── Grounding Validation ──────────────────────────────────────────────────
    # Drop any match in updated_matches that was not in the original input list.
    # This prevents the chat agent from silently injecting hallucinated projects.
    raw_updated = result.get("updated_matches", current_matches)
    validated_matches = [
        m for m in raw_updated
        if (
            m.get("candidate_id") in valid_identifiers
            or m.get("project_name") in valid_identifiers
        )
    ]

    dropped = len(raw_updated) - len(validated_matches)
    if dropped > 0:
        print(f"[KB CHAT] Dropped {dropped} hallucinated match(es) not in input set")
        # Append a note to the reply so the user knows
        original_reply = result.get("reply", "")
        result["reply"] = (
            original_reply
            + f"\n\n_(Note: {dropped} project(s) not found in your knowledge base were removed from results.)_"
        )

    result["updated_matches"] = validated_matches if validated_matches else current_matches

    print(f"[KB CHAT] action={result.get('action_taken')} | "
          f"matches={len(result['updated_matches'])} | "
          f"dropped_hallucinations={dropped} | "
          f"search_query={result.get('search_query')}")

    return result