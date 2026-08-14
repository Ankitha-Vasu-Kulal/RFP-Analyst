"""
functions/kb_matcher.py
========================
KB Matcher — finds the most relevant past projects for a given RFP.

Pipeline:
  Step 1 — Vector search (no LLM)
  Step 2 — LLM ranking (1 call)

Returns structured KB intelligence for scoring + proposal generation

HALLUCINATION FIX (applied):
  - Candidates are assigned unique candidate_ids before the LLM call
  - System prompt explicitly forbids inventing projects not in the input list
  - Post-parse validation filters out any match whose candidate_id was not
    in the original input set — hallucinated entries are dropped automatically
"""

import json
from typing import Optional

from openai import AsyncOpenAI
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate

from vector_store.kb_store import search, index_exists
from config.settings import OPENAI_API_KEY, MODEL_NAME


# ── Prompt ────────────────────────────────────────────────────────────────────

KB_RANKER_SYSTEM = """You are a bid proposal analyst ranking EXISTING past project records.

CRITICAL RULES — violating these makes your output invalid:
- You MUST only return projects from the CANDIDATE LIST provided to you. Do NOT invent,
  infer, or add any project not explicitly present in that list.
- Use the exact candidate_id field from each candidate in your response. If a candidate_id
  is not in the input list, do not include it.
- Copy project_name, client, sector, and technologies exactly as they appear in the candidate.
  Do not paraphrase, rename, or embellish these fields.
- chunk_text must be a verbatim excerpt from the candidate's "excerpt" field — do not rewrite it.
- If no candidates are genuinely relevant to the RFP, return an empty array [].

Given an RFP summary and a numbered list of candidate past project chunks (retrieved from a
vector database of ingested documents), return only the relevant ones ranked by fit.

Focus on:
- Technical stack overlap
- Sector and domain match
- Scope similarity
- Scale and complexity match

CRITICAL: Respond ONLY with a valid JSON array. No markdown, no preamble, no trailing text.

Return this exact structure:
[
  {{
    "candidate_id": "<must match a candidate_id from the input list exactly>",
    "rank": 1,
    "project_name": "<copied exactly from the candidate>",
    "client": "<copied exactly from the candidate>",
    "sector": "<copied exactly from the candidate>",
    "technologies": "<copied exactly from the candidate>",
    "relevance_score": 85,
    "why_relevant": "2-3 sentence explanation grounded in the candidate excerpt",
    "key_overlap": ["specific technology or domain found in the candidate"],
    "chunk_text": "verbatim excerpt from the candidate text"
  }}
]

Include up to 5 projects. Return [] if nothing is genuinely relevant.
"""

KB_RANKER_USER = """RFP SUMMARY:
{rfp_summary}

CANDIDATE PAST PROJECTS (these are the ONLY projects you may reference):
{candidates}

Rank only the candidates above by relevance to the RFP. Return a JSON array.
Do not add any project that is not in this list.
"""


# ── Embedding ─────────────────────────────────────────────────────────────────

async def embed_query(text: str) -> list:
    """Embed query using same embedding model used during ingestion"""
    client = AsyncOpenAI(api_key=OPENAI_API_KEY)

    response = await client.embeddings.create(
        model="text-embedding-3-small",
        input=[text],
    )

    return response.data[0].embedding


# ── Main matcher ──────────────────────────────────────────────────────────────

async def run_kb_matcher(
    rfp_summary: dict,
    llm: ChatOpenAI,
    callbacks: list,
    top_k: int = 5,
) -> dict:
    """
    Run KB Matcher

    Returns:
      matches
      match_count
      confidence
      top_match
      total_searched
      kb_empty
    """

    print("[KB_MATCHER] Starting KB matching...")

    # ── Guard: empty KB ───────────────────────────────────────────────────────
    if not index_exists():
        print("[KB_MATCHER] Knowledge base empty")

        return {
            "matches": [],
            "match_count": 0,
            "confidence": "LOW",
            "top_match": None,
            "total_searched": 0,
            "kb_empty": True,
            "message": "Knowledge base empty. Upload documents first.",
        }

    # ── Step 1: Build search query ────────────────────────────────────────────
    scope = rfp_summary.get("scope_of_work", {})
    tech = rfp_summary.get("technical_requirements", {})
    overview = rfp_summary.get("project_overview", {})

    query_parts = []

    if overview.get("brief_description"):
        query_parts.append(overview["brief_description"])

    if scope.get("primary_objectives"):
        query_parts.append(" ".join(scope["primary_objectives"][:3]))

    if tech.get("mandatory"):
        query_parts.append(" ".join(tech["mandatory"][:5]))

    if tech.get("technology_stack"):
        query_parts.append(" ".join(tech["technology_stack"][:5]))

    query_text = " ".join(query_parts)[:2000]

    print(f"[KB_MATCHER] Query length: {len(query_text)}")

    # ── Step 2: Vector Search ─────────────────────────────────────────────────
    query_embedding = await embed_query(query_text)

    raw_results = search(query_embedding, top_k=15)

    if not raw_results:
        print("[KB_MATCHER] No results found")

        return {
            "matches": [],
            "match_count": 0,
            "confidence": "LOW",
            "top_match": None,
            "total_searched": 0,
            "kb_empty": False,
            "message": "No relevant documents found",
        }

    # ── Step 3: Group by document ─────────────────────────────────────────────
    best_per_doc = {}

    for chunk in raw_results:
        doc_key = chunk.get("file_name", chunk.get("doc_id"))

        if (
            doc_key not in best_per_doc
            or chunk["score"] > best_per_doc[doc_key]["score"]
        ):
            best_per_doc[doc_key] = chunk

    candidates = list(best_per_doc.values())[:8]

    print(f"[KB_MATCHER] Candidates found: {len(candidates)}")

    # ── Step 4: Build candidates with unique IDs ──────────────────────────────
    # Each candidate gets a stable candidate_id derived from its file_name / doc_id.
    # This is the allowlist used to validate LLM output — any match returned by the
    # LLM whose candidate_id is not in this set is a hallucination and is dropped.
    valid_ids = set()
    candidate_list = []

    for i, c in enumerate(candidates):
        cid = c.get("file_name", c.get("doc_id", f"candidate_{i}"))
        valid_ids.add(cid)
        candidate_list.append({
            "candidate_id": cid,
            "project_name": c.get("project_name", "Unknown"),
            "client": c.get("client", "Unknown"),
            "sector": c.get("sector", "Unknown"),
            "technologies": c.get("technologies", "Unknown"),
            "similarity_score": round(c["score"], 4),
            "excerpt": c["text"][:400],
        })

    candidates_text = json.dumps(candidate_list, indent=2)

    print(f"[KB_MATCHER] Valid candidate IDs: {valid_ids}")

    # ── Step 5: LLM Ranking ───────────────────────────────────────────────────
    prompt = ChatPromptTemplate.from_messages([
        ("system", KB_RANKER_SYSTEM),
        ("human", KB_RANKER_USER),
    ])

    response = await (prompt | llm).ainvoke(
        {
            "rfp_summary": json.dumps(rfp_summary, indent=2)[:3000],
            "candidates": candidates_text,
        },
        config={"callbacks": callbacks},
    )

    raw = response.content.strip()

    # Strip markdown fences if the model wraps in ```json ... ```
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()

    # ── Safe JSON Parse ───────────────────────────────────────────────────────
    try:
        parsed = json.loads(raw) if raw.startswith("[") else []
    except Exception:
        print("[KB_MATCHER] JSON parse failed")
        parsed = []

    # ── Grounding Validation ──────────────────────────────────────────────────
    # CRITICAL: drop any match whose candidate_id is not in the input set.
    # This is the hard safety net against LLM hallucination — even if the model
    # invents a project that sounds plausible, it will not have a valid candidate_id
    # from the FAISS results and will be filtered out here.
    validated = [
        m for m in parsed
        if isinstance(m, dict) and m.get("candidate_id") in valid_ids
    ]

    dropped = len(parsed) - len(validated)
    if dropped > 0:
        print(f"[KB_MATCHER] Dropped {dropped} hallucinated match(es) not in candidate set")

    matches = validated[:top_k]

    # ── Confidence Calculation ────────────────────────────────────────────────
    match_count = len(matches)

    if match_count >= 3:
        confidence = "HIGH"
    elif match_count >= 1:
        confidence = "MEDIUM"
    else:
        confidence = "LOW"

    top_match = matches[0]["project_name"] if matches else None

    print(
        f"[KB_MATCHER] matches={match_count} | "
        f"confidence={confidence} | "
        f"searched={len(raw_results)} | "
        f"dropped_hallucinations={dropped}"
    )

    # ── Final Return ──────────────────────────────────────────────────────────
    return {
        "matches": matches,
        "match_count": match_count,
        "confidence": confidence,
        "top_match": top_match,
        "total_searched": len(raw_results),
        "candidates_found": len(candidates),
        "kb_empty": False,
    }
