# # """
# # database/db.py
# # ==============
# # All database operations for the RFP automation system.

# # Tables:
# #   rfp_documents    — raw text + summary for every uploaded RFP
# #   bid_scores       — scorer output for every rfp_id that has been scored
# #   company_profiles — single-row config table for the vendor's profile

# # Design decisions:
# #   - SQLite for POC: zero setup, zero cost, file-based, works on any machine.
# #   - check_same_thread=False: required because FastAPI runs handlers in a
# #     thread pool separate from the main thread.
# #   - row_factory=sqlite3.Row: makes query results behave like dicts so you
# #     can write row["rfp_id"] instead of row[0].
# #   - Every function opens and closes its own connection via get_db().
# #     This avoids connection state issues across async requests.
# # """

# # import json
# # import sqlite3
# # import time
# # import uuid
# # from contextlib import contextmanager

# # from config.settings import DB_PATH, DEFAULT_COMPANY_PROFILE


# # # ── Connection manager ────────────────────────────────────────────────────────

# # @contextmanager
# # def get_db():
# #     """
# #     Context manager for SQLite connections.
# #     Always closes the connection — even if an exception is raised inside
# #     the with block. Use like:

# #         with get_db() as conn:
# #             conn.execute(...)
# #             conn.commit()
# #     """
# #     conn = sqlite3.connect(DB_PATH, check_same_thread=False)
# #     conn.row_factory = sqlite3.Row
# #     try:
# #         yield conn
# #     finally:
# #         conn.close()


# # # ── Initialisation ────────────────────────────────────────────────────────────

# # def init_db() -> None:
# #     """
# #     Create all tables if they don't exist. Safe to call on every restart
# #     because of IF NOT EXISTS — existing data is never touched.
# #     """
# #     with get_db() as conn:

# #         # Table 1 — RFP documents
# #         # Stores the raw extracted text and structured summary for every RFP.
# #         # raw_text is stored BEFORE any LLM calls (crash-safe).
# #         # summary_json is added AFTER the 3-call pipeline completes.
# #         conn.execute("""
# #             CREATE TABLE IF NOT EXISTS rfp_documents (
# #                 rfp_id       TEXT PRIMARY KEY,
# #                 source_name  TEXT NOT NULL,
# #                 raw_text     TEXT NOT NULL,
# #                 summary_json TEXT,
# #                 created_at   REAL NOT NULL,
# #                 processed_at REAL
# #             )
# #         """)

# #         # Table 2 — Bid scores
# #         # One row per scoring call. Top-level fields duplicated as real
# #         # columns for easy filtering without JSON parsing.
# #         conn.execute("""
# #             CREATE TABLE IF NOT EXISTS bid_scores (
# #                 score_id       TEXT PRIMARY KEY,
# #                 rfp_id         TEXT NOT NULL,
# #                 overall_score  INTEGER NOT NULL,
# #                 recommendation TEXT NOT NULL,
# #                 confidence     TEXT NOT NULL,
# #                 score_json     TEXT NOT NULL,
# #                 scored_at      REAL NOT NULL,
# #                 FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
# #             )
# #         """)

# #         # Table 3 — Company profile
# #         # Single-row table. profile_id is always "default".
# #         # Use INSERT OR REPLACE to update — never INSERT a second row.
# #         conn.execute("""
# #             CREATE TABLE IF NOT EXISTS company_profiles (
# #                 profile_id   TEXT PRIMARY KEY,
# #                 profile_json TEXT NOT NULL,
# #                 updated_at   REAL NOT NULL
# #             )
# #         """)

# #         conn.commit()


# # def seed_default_profile() -> None:
# #     """
# #     Insert the default company profile if no profile exists yet.
# #     Idempotent — does nothing if a profile already exists so manual
# #     updates via PUT /api/company-profile are never overwritten on restart.
# #     """
# #     with get_db() as conn:
# #         exists = conn.execute(
# #             "SELECT 1 FROM company_profiles WHERE profile_id = 'default'"
# #         ).fetchone()

# #         if not exists:
# #             conn.execute(
# #                 """
# #                 INSERT INTO company_profiles (profile_id, profile_json, updated_at)
# #                 VALUES ('default', ?, ?)
# #                 """,
# #                 (json.dumps(DEFAULT_COMPANY_PROFILE), time.time())
# #             )
# #             conn.commit()
# #             print("[DB] Default company profile seeded")
# #         else:
# #             print("[DB] Company profile already exists — skipping seed")


# # # ── RFP Documents ─────────────────────────────────────────────────────────────

# # def store_raw_text(rfp_id: str, source_name: str, raw_text: str) -> None:
# #     """
# #     Persist raw extracted text immediately after extraction.
# #     Called BEFORE any LLM calls — if the pipeline fails mid-way,
# #     the source text is already safe and can be reprocessed.
# #     """
# #     with get_db() as conn:
# #         conn.execute(
# #             """
# #             INSERT INTO rfp_documents (rfp_id, source_name, raw_text, created_at)
# #             VALUES (?, ?, ?, ?)
# #             """,
# #             (rfp_id, source_name, raw_text, time.time())
# #         )
# #         conn.commit()


# # def store_summary(rfp_id: str, summary: dict) -> None:
# #     """
# #     Update the existing row with the completed summary JSON.
# #     Called after all 3 LLM calls succeed and the output is validated.
# #     """
# #     with get_db() as conn:
# #         conn.execute(
# #             """
# #             UPDATE rfp_documents
# #             SET summary_json = ?, processed_at = ?
# #             WHERE rfp_id = ?
# #             """,
# #             (json.dumps(summary), time.time(), rfp_id)
# #         )
# #         conn.commit()


# # def fetch_rfp(rfp_id: str):
# #     """Retrieve a full RFP record by ID. Returns None if not found."""
# #     with get_db() as conn:
# #         return conn.execute(
# #             "SELECT * FROM rfp_documents WHERE rfp_id = ?", (rfp_id,)
# #         ).fetchone()


# # # ── Bid Scores ────────────────────────────────────────────────────────────────

# # def store_bid_score(rfp_id: str, score_data: dict) -> str:
# #     """
# #     Persist scorer output to bid_scores table.
# #     Returns the generated score_id.
# #     """
# #     score_id = str(uuid.uuid4())
# #     with get_db() as conn:
# #         conn.execute(
# #             """
# #             INSERT INTO bid_scores
# #                 (score_id, rfp_id, overall_score, recommendation,
# #                  confidence, score_json, scored_at)
# #             VALUES (?, ?, ?, ?, ?, ?, ?)
# #             """,
# #             (
# #                 score_id, rfp_id,
# #                 score_data.get("overall_score", 0),
# #                 score_data.get("recommendation", "REVIEW"),
# #                 score_data.get("confidence", "LOW"),
# #                 json.dumps(score_data),
# #                 time.time()
# #             )
# #         )
# #         conn.commit()
# #     return score_id


# # def fetch_bid_score(rfp_id: str):
# #     """
# #     Retrieve the most recent bid score for an rfp_id.
# #     Returns None if the RFP has not been scored yet.
# #     """
# #     with get_db() as conn:
# #         return conn.execute(
# #             """
# #             SELECT * FROM bid_scores
# #             WHERE rfp_id = ?
# #             ORDER BY scored_at DESC
# #             LIMIT 1
# #             """,
# #             (rfp_id,)
# #         ).fetchone()


# # # ── Company Profile ───────────────────────────────────────────────────────────

# # def get_company_profile() -> dict:
# #     """
# #     Retrieve the current company profile.
# #     Falls back to DEFAULT_COMPANY_PROFILE if the DB row is missing.
# #     """
# #     with get_db() as conn:
# #         row = conn.execute(
# #             "SELECT profile_json FROM company_profiles WHERE profile_id = 'default'"
# #         ).fetchone()
# #     return json.loads(row["profile_json"]) if row else DEFAULT_COMPANY_PROFILE


# # def update_company_profile(new_profile: dict) -> None:
# #     """
# #     Overwrite the company profile.
# #     INSERT OR REPLACE handles both first insert and subsequent updates.
# #     """
# #     with get_db() as conn:
# #         conn.execute(
# #             """
# #             INSERT OR REPLACE INTO company_profiles (profile_id, profile_json, updated_at)
# #             VALUES ('default', ?, ?)
# #             """,
# #             (json.dumps(new_profile), time.time())
# #         )
# #         conn.commit()

# """
# database/db.py
# ==============
# All database operations for the RFP automation system.

# Tables:
#   rfp_documents    — raw text + summary for every uploaded RFP
#   bid_scores       — scorer output for every rfp_id that has been scored
#   company_profiles — single-row config table for the vendor's profile
#   gate_decisions   — human Gate 1 bid/no-bid decisions with reason and timestamp

# Design decisions:
#   - SQLite for POC: zero setup, zero cost, file-based, works on any machine.
#   - check_same_thread=False: required because FastAPI runs handlers in a
#     thread pool separate from the main thread.
#   - row_factory=sqlite3.Row: makes query results behave like dicts so you
#     can write row["rfp_id"] instead of row[0].
#   - Every function opens and closes its own connection via get_db().
#     This avoids connection state issues across async requests.
# """

# import json
# import sqlite3
# import time
# import uuid
# from contextlib import contextmanager

# from config.settings import DB_PATH, DEFAULT_COMPANY_PROFILE


# # ── Connection manager ────────────────────────────────────────────────────────

# @contextmanager
# def get_db():
#     """
#     Context manager for SQLite connections.
#     Always closes the connection — even if an exception is raised inside
#     the with block. Use like:

#         with get_db() as conn:
#             conn.execute(...)
#             conn.commit()
#     """
#     conn = sqlite3.connect(DB_PATH, check_same_thread=False)
#     conn.row_factory = sqlite3.Row
#     try:
#         yield conn
#     finally:
#         conn.close()


# # ── Initialisation ────────────────────────────────────────────────────────────

# def init_db() -> None:
#     """
#     Create all tables if they don't exist. Safe to call on every restart
#     because of IF NOT EXISTS — existing data is never touched.
#     """
#     with get_db() as conn:

#         # Table 1 — RFP documents
#         # Stores the raw extracted text and structured summary for every RFP.
#         # raw_text is stored BEFORE any LLM calls (crash-safe).
#         # summary_json is added AFTER the 3-call pipeline completes.
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS rfp_documents (
#                 rfp_id       TEXT PRIMARY KEY,
#                 source_name  TEXT NOT NULL,
#                 raw_text     TEXT NOT NULL,
#                 summary_json TEXT,
#                 created_at   REAL NOT NULL,
#                 processed_at REAL
#             )
#         """)

#         # Table 2 — Bid scores
#         # One row per scoring call. Top-level fields duplicated as real
#         # columns for easy filtering without JSON parsing.
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS bid_scores (
#                 score_id       TEXT PRIMARY KEY,
#                 rfp_id         TEXT NOT NULL,
#                 overall_score  INTEGER NOT NULL,
#                 recommendation TEXT NOT NULL,
#                 confidence     TEXT NOT NULL,
#                 score_json     TEXT NOT NULL,
#                 scored_at      REAL NOT NULL,
#                 FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
#             )
#         """)

#         # Table 3 — Company profile
#         # Single-row table. profile_id is always "default".
#         # Use INSERT OR REPLACE to update — never INSERT a second row.
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS company_profiles (
#                 profile_id   TEXT PRIMARY KEY,
#                 profile_json TEXT NOT NULL,
#                 updated_at   REAL NOT NULL
#             )
#         """)

#         # Table 4 — Gate decisions
#         # Records the human's Gate 1 decision for every scored RFP.
#         # decision: BID | NO_BID
#         # reason:   optional free-text note from the human
#         # decided_at: unix timestamp of when the button was clicked
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS gate_decisions (
#                 decision_id  TEXT PRIMARY KEY,
#                 rfp_id       TEXT NOT NULL,
#                 gate         INTEGER NOT NULL DEFAULT 1,
#                 decision     TEXT NOT NULL,
#                 reason       TEXT,
#                 decided_at   REAL NOT NULL,
#                 FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
#             )
#         """)

#         conn.commit()


# def seed_default_profile() -> None:
#     """
#     Insert the default company profile if no profile exists yet.
#     Idempotent — does nothing if a profile already exists so manual
#     updates via PUT /api/company-profile are never overwritten on restart.
#     """
#     with get_db() as conn:
#         exists = conn.execute(
#             "SELECT 1 FROM company_profiles WHERE profile_id = 'default'"
#         ).fetchone()

#         if not exists:
#             conn.execute(
#                 """
#                 INSERT INTO company_profiles (profile_id, profile_json, updated_at)
#                 VALUES ('default', ?, ?)
#                 """,
#                 (json.dumps(DEFAULT_COMPANY_PROFILE), time.time())
#             )
#             conn.commit()
#             print("[DB] Default company profile seeded")
#         else:
#             print("[DB] Company profile already exists — skipping seed")


# # ── RFP Documents ─────────────────────────────────────────────────────────────

# def store_raw_text(rfp_id: str, source_name: str, raw_text: str) -> None:
#     """
#     Persist raw extracted text immediately after extraction.
#     Called BEFORE any LLM calls — if the pipeline fails mid-way,
#     the source text is already safe and can be reprocessed.
#     """
#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT INTO rfp_documents (rfp_id, source_name, raw_text, created_at)
#             VALUES (?, ?, ?, ?)
#             """,
#             (rfp_id, source_name, raw_text, time.time())
#         )
#         conn.commit()


# def store_summary(rfp_id: str, summary: dict) -> None:
#     """
#     Update the existing row with the completed summary JSON.
#     Called after all 3 LLM calls succeed and the output is validated.
#     """
#     with get_db() as conn:
#         conn.execute(
#             """
#             UPDATE rfp_documents
#             SET summary_json = ?, processed_at = ?
#             WHERE rfp_id = ?
#             """,
#             (json.dumps(summary), time.time(), rfp_id)
#         )
#         conn.commit()


# def fetch_rfp(rfp_id: str):
#     """Retrieve a full RFP record by ID. Returns None if not found."""
#     with get_db() as conn:
#         return conn.execute(
#             "SELECT * FROM rfp_documents WHERE rfp_id = ?", (rfp_id,)
#         ).fetchone()


# # ── Bid Scores ────────────────────────────────────────────────────────────────

# def store_bid_score(rfp_id: str, score_data: dict) -> str:
#     """
#     Persist scorer output to bid_scores table.
#     Returns the generated score_id.
#     """
#     score_id = str(uuid.uuid4())
#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT INTO bid_scores
#                 (score_id, rfp_id, overall_score, recommendation,
#                  confidence, score_json, scored_at)
#             VALUES (?, ?, ?, ?, ?, ?, ?)
#             """,
#             (
#                 score_id, rfp_id,
#                 score_data.get("overall_score", 0),
#                 score_data.get("recommendation", "REVIEW"),
#                 score_data.get("confidence", "LOW"),
#                 json.dumps(score_data),
#                 time.time()
#             )
#         )
#         conn.commit()
#     return score_id


# def fetch_bid_score(rfp_id: str):
#     """
#     Retrieve the most recent bid score for an rfp_id.
#     Returns None if the RFP has not been scored yet.
#     """
#     with get_db() as conn:
#         return conn.execute(
#             """
#             SELECT * FROM bid_scores
#             WHERE rfp_id = ?
#             ORDER BY scored_at DESC
#             LIMIT 1
#             """,
#             (rfp_id,)
#         ).fetchone()


# # ── Company Profile ───────────────────────────────────────────────────────────

# def get_company_profile() -> dict:
#     """
#     Retrieve the current company profile.
#     Falls back to DEFAULT_COMPANY_PROFILE if the DB row is missing.
#     """
#     with get_db() as conn:
#         row = conn.execute(
#             "SELECT profile_json FROM company_profiles WHERE profile_id = 'default'"
#         ).fetchone()
#     return json.loads(row["profile_json"]) if row else DEFAULT_COMPANY_PROFILE


# def update_company_profile(new_profile: dict) -> None:
#     """
#     Overwrite the company profile.
#     INSERT OR REPLACE handles both first insert and subsequent updates.
#     """
#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT OR REPLACE INTO company_profiles (profile_id, profile_json, updated_at)
#             VALUES ('default', ?, ?)
#             """,
#             (json.dumps(new_profile), time.time())
#         )
#         conn.commit()


# # ── Gate Decisions ────────────────────────────────────────────────────────────

# def store_gate_decision(rfp_id: str, gate: int, decision: str,
#                         reason: str = None) -> str:
#     """
#     Record a human gate decision.

#     Args:
#       rfp_id:   the RFP being decided on
#       gate:     which gate (1 = bid/no-bid, future: 2, 3, 4, 5)
#       decision: "BID" or "NO_BID"
#       reason:   optional free-text note the human typed

#     Returns the generated decision_id.

#     Called by: POST /api/decision/{rfp_id}
#     """
#     decision_id = str(uuid.uuid4())
#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT INTO gate_decisions
#                 (decision_id, rfp_id, gate, decision, reason, decided_at)
#             VALUES (?, ?, ?, ?, ?, ?)
#             """,
#             (decision_id, rfp_id, gate, decision.upper(), reason, time.time())
#         )
#         conn.commit()
#     return decision_id


# def fetch_gate_decision(rfp_id: str, gate: int = 1):
#     """
#     Retrieve the most recent human decision for an rfp_id + gate.
#     Returns None if no decision has been recorded yet.

#     Called by: GET /api/decision/{rfp_id}
#     """
#     with get_db() as conn:
#         return conn.execute(
#             """
#             SELECT * FROM gate_decisions
#             WHERE rfp_id = ? AND gate = ?
#             ORDER BY decided_at DESC
#             LIMIT 1
#             """,
#             (rfp_id, gate)
#         ).fetchone()

# """
# database/db.py
# ==============
# All database operations for the RFP automation system.

# Tables:
#   rfp_documents    — raw text + summary for every uploaded RFP
#   bid_scores       — scorer output for every rfp_id that has been scored
#   company_profiles — single-row config table for the vendor's profile
#   gate_decisions   — human Gate 1 bid/no-bid decisions with reason and timestamp
#   kb_documents     — metadata for every document ingested into the knowledge base

# Design decisions:
#   - SQLite for POC: zero setup, zero cost, file-based, works on any machine.
#   - check_same_thread=False: required because FastAPI runs handlers in a
#     thread pool separate from the main thread.
#   - row_factory=sqlite3.Row: makes query results behave like dicts so you
#     can write row["rfp_id"] instead of row[0].
#   - Every function opens and closes its own connection via get_db().
#     This avoids connection state issues across async requests.
# """

# import json
# import sqlite3
# import time
# import uuid
# from contextlib import contextmanager

# from config.settings import DB_PATH, DEFAULT_COMPANY_PROFILE


# # ── Connection manager ────────────────────────────────────────────────────────

# @contextmanager
# def get_db():
#     """
#     Context manager for SQLite connections.
#     Always closes the connection — even if an exception is raised inside
#     the with block. Use like:

#         with get_db() as conn:
#             conn.execute(...)
#             conn.commit()
#     """
#     conn = sqlite3.connect(DB_PATH, check_same_thread=False)
#     conn.row_factory = sqlite3.Row
#     try:
#         yield conn
#     finally:
#         conn.close()


# # ── Initialisation ────────────────────────────────────────────────────────────

# def init_db() -> None:
#     """
#     Create all tables if they don't exist. Safe to call on every restart
#     because of IF NOT EXISTS — existing data is never touched.
#     """
#     with get_db() as conn:

#         # Table 1 — RFP documents
#         # Stores the raw extracted text and structured summary for every RFP.
#         # raw_text is stored BEFORE any LLM calls (crash-safe).
#         # summary_json is added AFTER the 3-call pipeline completes.
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS rfp_documents (
#                 rfp_id       TEXT PRIMARY KEY,
#                 source_name  TEXT NOT NULL,
#                 raw_text     TEXT NOT NULL,
#                 summary_json TEXT,
#                 created_at   REAL NOT NULL,
#                 processed_at REAL
#             )
#         """)

#         # Table 2 — Bid scores
#         # One row per scoring call. Top-level fields duplicated as real
#         # columns for easy filtering without JSON parsing.
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS bid_scores (
#                 score_id       TEXT PRIMARY KEY,
#                 rfp_id         TEXT NOT NULL,
#                 overall_score  INTEGER NOT NULL,
#                 recommendation TEXT NOT NULL,
#                 confidence     TEXT NOT NULL,
#                 score_json     TEXT NOT NULL,
#                 scored_at      REAL NOT NULL,
#                 FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
#             )
#         """)

#         # Table 3 — Company profile
#         # Single-row table. profile_id is always "default".
#         # Use INSERT OR REPLACE to update — never INSERT a second row.
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS company_profiles (
#                 profile_id   TEXT PRIMARY KEY,
#                 profile_json TEXT NOT NULL,
#                 updated_at   REAL NOT NULL
#             )
#         """)

#         # Table 4 — Gate decisions
#         # Records the human's Gate 1 decision for every scored RFP.
#         # decision: BID | NO_BID
#         # reason:   optional free-text note from the human
#         # decided_at: unix timestamp of when the button was clicked
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS gate_decisions (
#                 decision_id  TEXT PRIMARY KEY,
#                 rfp_id       TEXT NOT NULL,
#                 gate         INTEGER NOT NULL DEFAULT 1,
#                 decision     TEXT NOT NULL,
#                 reason       TEXT,
#                 decided_at   REAL NOT NULL,
#                 FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
#             )
#         """)

#         # Table 5 — KB Documents
#         # Tracks every document ingested into the FAISS knowledge base.
#         # The actual vectors live in the FAISS index on disk.
#         # This table stores the metadata so we can display what's in the KB,
#         # filter searches by sector, and avoid re-ingesting the same file.
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS kb_documents (
#                 doc_id       TEXT PRIMARY KEY,
#                 file_name    TEXT NOT NULL,
#                 project_name TEXT,
#                 client       TEXT,
#                 sector       TEXT,
#                 technologies TEXT,
#                 chunk_count  INTEGER NOT NULL DEFAULT 0,
#                 ingested_at  REAL NOT NULL
#             )
#         """)

#         conn.commit()


# def seed_default_profile() -> None:
#     """
#     Insert the default company profile if no profile exists yet.
#     Idempotent — does nothing if a profile already exists so manual
#     updates via PUT /api/company-profile are never overwritten on restart.
#     """
#     with get_db() as conn:
#         exists = conn.execute(
#             "SELECT 1 FROM company_profiles WHERE profile_id = 'default'"
#         ).fetchone()

#         if not exists:
#             conn.execute(
#                 """
#                 INSERT INTO company_profiles (profile_id, profile_json, updated_at)
#                 VALUES ('default', ?, ?)
#                 """,
#                 (json.dumps(DEFAULT_COMPANY_PROFILE), time.time())
#             )
#             conn.commit()
#             print("[DB] Default company profile seeded")
#         else:
#             print("[DB] Company profile already exists — skipping seed")


# # ── RFP Documents ─────────────────────────────────────────────────────────────

# def store_raw_text(rfp_id: str, source_name: str, raw_text: str) -> None:
#     """
#     Persist raw extracted text immediately after extraction.
#     Called BEFORE any LLM calls — if the pipeline fails mid-way,
#     the source text is already safe and can be reprocessed.
#     """
#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT INTO rfp_documents (rfp_id, source_name, raw_text, created_at)
#             VALUES (?, ?, ?, ?)
#             """,
#             (rfp_id, source_name, raw_text, time.time())
#         )
#         conn.commit()


# def store_summary(rfp_id: str, summary: dict) -> None:
#     """
#     Update the existing row with the completed summary JSON.
#     Called after all 3 LLM calls succeed and the output is validated.
#     """
#     with get_db() as conn:
#         conn.execute(
#             """
#             UPDATE rfp_documents
#             SET summary_json = ?, processed_at = ?
#             WHERE rfp_id = ?
#             """,
#             (json.dumps(summary), time.time(), rfp_id)
#         )
#         conn.commit()


# def fetch_rfp(rfp_id: str):
#     """Retrieve a full RFP record by ID. Returns None if not found."""
#     with get_db() as conn:
#         return conn.execute(
#             "SELECT * FROM rfp_documents WHERE rfp_id = ?", (rfp_id,)
#         ).fetchone()


# # ── Bid Scores ────────────────────────────────────────────────────────────────

# def store_bid_score(rfp_id: str, score_data: dict) -> str:
#     """
#     Persist scorer output to bid_scores table.
#     Returns the generated score_id.
#     """
#     score_id = str(uuid.uuid4())
#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT INTO bid_scores
#                 (score_id, rfp_id, overall_score, recommendation,
#                  confidence, score_json, scored_at)
#             VALUES (?, ?, ?, ?, ?, ?, ?)
#             """,
#             (
#                 score_id, rfp_id,
#                 score_data.get("overall_score", 0),
#                 score_data.get("recommendation", "REVIEW"),
#                 score_data.get("confidence", "LOW"),
#                 json.dumps(score_data),
#                 time.time()
#             )
#         )
#         conn.commit()
#     return score_id


# def fetch_bid_score(rfp_id: str):
#     """
#     Retrieve the most recent bid score for an rfp_id.
#     Returns None if the RFP has not been scored yet.
#     """
#     with get_db() as conn:
#         return conn.execute(
#             """
#             SELECT * FROM bid_scores
#             WHERE rfp_id = ?
#             ORDER BY scored_at DESC
#             LIMIT 1
#             """,
#             (rfp_id,)
#         ).fetchone()


# # ── Company Profile ───────────────────────────────────────────────────────────

# def get_company_profile() -> dict:
#     """
#     Retrieve the current company profile.
#     Falls back to DEFAULT_COMPANY_PROFILE if the DB row is missing.
#     """
#     with get_db() as conn:
#         row = conn.execute(
#             "SELECT profile_json FROM company_profiles WHERE profile_id = 'default'"
#         ).fetchone()
#     return json.loads(row["profile_json"]) if row else DEFAULT_COMPANY_PROFILE


# def update_company_profile(new_profile: dict) -> None:
#     """
#     Overwrite the company profile.
#     INSERT OR REPLACE handles both first insert and subsequent updates.
#     """
#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT OR REPLACE INTO company_profiles (profile_id, profile_json, updated_at)
#             VALUES ('default', ?, ?)
#             """,
#             (json.dumps(new_profile), time.time())
#         )
#         conn.commit()


# # ── Gate Decisions ────────────────────────────────────────────────────────────

# def store_gate_decision(rfp_id: str, gate: int, decision: str,
#                         reason: str = None) -> str:
#     """
#     Record a human gate decision.

#     Args:
#       rfp_id:   the RFP being decided on
#       gate:     which gate (1 = bid/no-bid, future: 2, 3, 4, 5)
#       decision: "BID" or "NO_BID"
#       reason:   optional free-text note the human typed

#     Returns the generated decision_id.

#     Called by: POST /api/decision/{rfp_id}
#     """
#     decision_id = str(uuid.uuid4())
#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT INTO gate_decisions
#                 (decision_id, rfp_id, gate, decision, reason, decided_at)
#             VALUES (?, ?, ?, ?, ?, ?)
#             """,
#             (decision_id, rfp_id, gate, decision.upper(), reason, time.time())
#         )
#         conn.commit()
#     return decision_id


# def fetch_gate_decision(rfp_id: str, gate: int = 1):
#     """
#     Retrieve the most recent human decision for an rfp_id + gate.
#     Returns None if no decision has been recorded yet.

#     Called by: GET /api/decision/{rfp_id}
#     """
#     with get_db() as conn:
#         return conn.execute(
#             """
#             SELECT * FROM gate_decisions
#             WHERE rfp_id = ? AND gate = ?
#             ORDER BY decided_at DESC
#             LIMIT 1
#             """,
#             (rfp_id, gate)
#         ).fetchone()


# # ── KB Documents ──────────────────────────────────────────────────────────────

# def store_kb_document(file_name: str, project_name: str = None,
#                       client: str = None, sector: str = None,
#                       technologies: str = None, chunk_count: int = 0) -> str:
#     """
#     Record a document that has been ingested into the FAISS knowledge base.
#     Returns the generated doc_id.

#     Called by: POST /api/kb/ingest after embeddings are stored in FAISS.
#     """
#     doc_id = str(uuid.uuid4())
#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT INTO kb_documents
#                 (doc_id, file_name, project_name, client,
#                  sector, technologies, chunk_count, ingested_at)
#             VALUES (?, ?, ?, ?, ?, ?, ?, ?)
#             """,
#             (doc_id, file_name, project_name, client,
#              sector, technologies, chunk_count, time.time())
#         )
#         conn.commit()
#     return doc_id


# def fetch_kb_documents() -> list:
#     """
#     Return all documents currently in the knowledge base.
#     Used by GET /api/kb/documents to show what's searchable.
#     """
#     with get_db() as conn:
#         rows = conn.execute(
#             "SELECT * FROM kb_documents ORDER BY ingested_at DESC"
#         ).fetchall()
#     return [dict(row) for row in rows]


# def delete_kb_document(doc_id: str) -> bool:
#     """
#     Remove a document record from the DB.
#     Note: also call kb_store.remove_doc(doc_id) to remove its vectors from FAISS.
#     Returns True if a row was deleted, False if doc_id was not found.
#     """
#     with get_db() as conn:
#         cursor = conn.execute(
#             "DELETE FROM kb_documents WHERE doc_id = ?", (doc_id,)
#         )
#         conn.commit()
#     return cursor.rowcount > 0


# def kb_document_exists(file_name: str) -> bool:
#     """
#     Check if a file has already been ingested by its filename.
#     Used to prevent duplicate ingestion of the same document.
#     """
#     with get_db() as conn:
#         row = conn.execute(
#             "SELECT 1 FROM kb_documents WHERE file_name = ?", (file_name,)
#         ).fetchone()
#     return row is not None

# """
# database/db.py
# ==============
# All database operations for the RFP automation system.

# Tables:
#   rfp_documents    — raw text + summary for every uploaded RFP
#   bid_scores       — scorer output for every rfp_id that has been scored
#   company_profiles — single-row config table for the vendor's profile
#   gate_decisions   — human Gate 1 bid/no-bid decisions with reason and timestamp
#   kb_documents     — metadata for every document ingested into the knowledge base

# Design decisions:
#   - SQLite for POC: zero setup, zero cost, file-based, works on any machine.
#   - check_same_thread=False: required because FastAPI runs handlers in a
#     thread pool separate from the main thread.
#   - row_factory=sqlite3.Row: makes query results behave like dicts so you
#     can write row["rfp_id"] instead of row[0].
#   - Every function opens and closes its own connection via get_db().
#     This avoids connection state issues across async requests.
# """

# import json
# import sqlite3
# import time
# import uuid
# from contextlib import contextmanager

# from config.settings import DB_PATH, DEFAULT_COMPANY_PROFILE


# # ── Connection manager ────────────────────────────────────────────────────────

# @contextmanager
# def get_db():
#     """
#     Context manager for SQLite connections.
#     Always closes the connection — even if an exception is raised inside
#     the with block. Use like:

#         with get_db() as conn:
#             conn.execute(...)
#             conn.commit()
#     """
#     conn = sqlite3.connect(DB_PATH, check_same_thread=False)
#     conn.row_factory = sqlite3.Row
#     try:
#         yield conn
#     finally:
#         conn.close()


# # ── Initialisation ────────────────────────────────────────────────────────────

# def init_db() -> None:
#     """
#     Create all tables if they don't exist. Safe to call on every restart
#     because of IF NOT EXISTS — existing data is never touched.
#     """
#     with get_db() as conn:

#         # Table 1 — RFP documents
#         # Stores the raw extracted text and structured summary for every RFP.
#         # raw_text is stored BEFORE any LLM calls (crash-safe).
#         # summary_json is added AFTER the 3-call pipeline completes.
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS rfp_documents (
#                 rfp_id       TEXT PRIMARY KEY,
#                 source_name  TEXT NOT NULL,
#                 raw_text     TEXT NOT NULL,
#                 summary_json TEXT,
#                 scorer_json  TEXT,
#                 content_hash TEXT,
#                 created_at   REAL NOT NULL,
#                 processed_at REAL
#             )
#         """)

#         # Table 2 — Bid scores
#         # One row per scoring call. Top-level fields duplicated as real
#         # columns for easy filtering without JSON parsing.
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS bid_scores (
#                 score_id       TEXT PRIMARY KEY,
#                 rfp_id         TEXT NOT NULL,
#                 overall_score  INTEGER NOT NULL,
#                 recommendation TEXT NOT NULL,
#                 confidence     TEXT NOT NULL,
#                 score_json     TEXT NOT NULL,
#                 scored_at      REAL NOT NULL,
#                 FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
#             )
#         """)

#         # Table 3 — Company profile
#         # Single-row table. profile_id is always "default".
#         # Use INSERT OR REPLACE to update — never INSERT a second row.
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS company_profiles (
#                 profile_id   TEXT PRIMARY KEY,
#                 profile_json TEXT NOT NULL,
#                 updated_at   REAL NOT NULL
#             )
#         """)

#         # Table 4 — Gate decisions
#         # Records the human's Gate 1 decision for every scored RFP.
#         # decision: BID | NO_BID
#         # reason:   optional free-text note from the human
#         # decided_at: unix timestamp of when the button was clicked
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS gate_decisions (
#                 decision_id  TEXT PRIMARY KEY,
#                 rfp_id       TEXT NOT NULL,
#                 gate         INTEGER NOT NULL DEFAULT 1,
#                 decision     TEXT NOT NULL,
#                 reason       TEXT,
#                 decided_at   REAL NOT NULL,
#                 FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
#             )
#         """)

#         # Table 5 — KB Documents
#         # Tracks every document ingested into the FAISS knowledge base.
#         # The actual vectors live in the FAISS index on disk.
#         # This table stores the metadata so we can display what's in the KB,
#         # filter searches by sector, and avoid re-ingesting the same file.
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS kb_documents (
#                 doc_id       TEXT PRIMARY KEY,
#                 file_name    TEXT NOT NULL,
#                 project_name TEXT,
#                 client       TEXT,
#                 sector       TEXT,
#                 technologies TEXT,
#                 chunk_count  INTEGER NOT NULL DEFAULT 0,
#                 ingested_at  REAL NOT NULL
#             )
#         """)

#         conn.commit()


# def migrate_db() -> None:
#     """
#     Run after init_db() on every startup.
#     Checks for tables that may be missing from an older DB file
#     and creates them without touching existing data.

#     This handles the case where the server was running with an older
#     version of db.py that did not have gate_decisions or kb_documents.
#     CREATE TABLE IF NOT EXISTS is idempotent — safe to call every time.
#     """
#     with get_db() as conn:
#         # Get list of existing tables
#         existing = {
#             row[0] for row in
#             conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
#         }

#         # Add content_hash column to rfp_documents if missing (older DBs)
#         try:
#             conn.execute("ALTER TABLE rfp_documents ADD COLUMN content_hash TEXT")
#             print("[DB] Migration: added content_hash column to rfp_documents")
#         except Exception:
#             pass  # column already exists

#         # Add scorer_json column to rfp_documents if missing (older DBs)
#         try:
#             conn.execute("ALTER TABLE rfp_documents ADD COLUMN scorer_json TEXT")
#             print("[DB] Migration: added scorer_json column to rfp_documents")
#         except Exception:
#             pass  # column already exists

#         if "gate_decisions" not in existing:
#             conn.execute("""
#                 CREATE TABLE IF NOT EXISTS gate_decisions (
#                     decision_id  TEXT PRIMARY KEY,
#                     rfp_id       TEXT NOT NULL,
#                     gate         INTEGER NOT NULL DEFAULT 1,
#                     decision     TEXT NOT NULL,
#                     reason       TEXT,
#                     decided_at   REAL NOT NULL,
#                     FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
#                 )
#             """)
#             print("[DB] Migration: created gate_decisions table")

#         if "kb_documents" not in existing:
#             conn.execute("""
#                 CREATE TABLE IF NOT EXISTS kb_documents (
#                     doc_id       TEXT PRIMARY KEY,
#                     file_name    TEXT NOT NULL,
#                     project_name TEXT,
#                     client       TEXT,
#                     sector       TEXT,
#                     technologies TEXT,
#                     chunk_count  INTEGER NOT NULL DEFAULT 0,
#                     ingested_at  REAL NOT NULL
#                 )
#             """)
#             print("[DB] Migration: created kb_documents table")

#         conn.commit()


# def seed_default_profile() -> None:
#     """
#     Insert the default company profile if no profile exists yet.
#     Idempotent — does nothing if a profile already exists so manual
#     updates via PUT /api/company-profile are never overwritten on restart.
#     """
#     with get_db() as conn:
#         exists = conn.execute(
#             "SELECT 1 FROM company_profiles WHERE profile_id = 'default'"
#         ).fetchone()

#         if not exists:
#             conn.execute(
#                 """
#                 INSERT INTO company_profiles (profile_id, profile_json, updated_at)
#                 VALUES ('default', ?, ?)
#                 """,
#                 (json.dumps(DEFAULT_COMPANY_PROFILE), time.time())
#             )
#             conn.commit()
#             print("[DB] Default company profile seeded")
#         else:
#             print("[DB] Company profile already exists — skipping seed")


# # ── RFP Documents ─────────────────────────────────────────────────────────────

# def store_raw_text(rfp_id: str, source_name: str, raw_text: str,
#                    content_hash: str = None) -> None:
#     """
#     Persist raw extracted text immediately after extraction.
#     content_hash is a SHA-256 of the raw text used for deduplication.
#     Called BEFORE any LLM calls — if the pipeline fails mid-way,
#     the source text is already safe and can be reprocessed.
#     """
#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT INTO rfp_documents
#                 (rfp_id, source_name, raw_text, content_hash, created_at)
#             VALUES (?, ?, ?, ?, ?)
#             """,
#             (rfp_id, source_name, raw_text, content_hash, time.time())
#         )
#         conn.commit()


# def fetch_rfp_by_hash(content_hash: str):
#     """
#     Look up an existing RFP by its content hash.
#     Returns the stored row if this exact document has been analysed before,
#     or None if this is a new document.
#     Used for deduplication — same file upload returns same rfp_id.
#     """
#     with get_db() as conn:
#         return conn.execute(
#             """
#             SELECT * FROM rfp_documents
#             WHERE content_hash = ? AND summary_json IS NOT NULL
#             ORDER BY created_at DESC
#             LIMIT 1
#             """,
#             (content_hash,)
#         ).fetchone()


# def store_summary(rfp_id: str, summary: dict) -> None:
#     """
#     Update the existing row with the completed summary JSON.
#     Called after all 3 LLM calls succeed and the output is validated.
#     """
#     with get_db() as conn:
#         conn.execute(
#             """
#             UPDATE rfp_documents
#             SET summary_json = ?, processed_at = ?
#             WHERE rfp_id = ?
#             """,
#             (json.dumps(summary), time.time(), rfp_id)
#         )
#         conn.commit()


# def store_scorer_input(rfp_id: str, scorer_input: dict) -> None:
#     """
#     Store the scorer_input JSON extracted by the analyser.
#     This is separate from summary_json — it contains verbatim clause
#     extractions specifically designed for the bid scorer to read.
#     Called at the same time as store_summary after Call 3 completes.
#     """
#     with get_db() as conn:
#         conn.execute(
#             """
#             UPDATE rfp_documents
#             SET scorer_json = ?
#             WHERE rfp_id = ?
#             """,
#             (json.dumps(scorer_input), rfp_id)
#         )
#         conn.commit()


# def fetch_scorer_input(rfp_id: str):
#     """
#     Retrieve scorer_input JSON for a given rfp_id.
#     Returns None if not yet extracted.
#     Called by: POST /api/score/{rfp_id}
#     """
#     with get_db() as conn:
#         row = conn.execute(
#             "SELECT scorer_json FROM rfp_documents WHERE rfp_id = ?",
#             (rfp_id,)
#         ).fetchone()
#     if row and row["scorer_json"]:
#         return json.loads(row["scorer_json"])
#     return None


# def fetch_rfp(rfp_id: str):
#     """Retrieve a full RFP record by ID. Returns None if not found."""
#     with get_db() as conn:
#         return conn.execute(
#             "SELECT * FROM rfp_documents WHERE rfp_id = ?", (rfp_id,)
#         ).fetchone()


# # ── Bid Scores ────────────────────────────────────────────────────────────────

# def store_bid_score(rfp_id: str, score_data: dict) -> str:
#     """
#     Persist scorer output to bid_scores table.
#     Returns the generated score_id.
#     """
#     score_id = str(uuid.uuid4())
#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT INTO bid_scores
#                 (score_id, rfp_id, overall_score, recommendation,
#                  confidence, score_json, scored_at)
#             VALUES (?, ?, ?, ?, ?, ?, ?)
#             """,
#             (
#                 score_id, rfp_id,
#                 score_data.get("overall_score", 0),
#                 score_data.get("recommendation", "REVIEW"),
#                 score_data.get("confidence", "LOW"),
#                 json.dumps(score_data),
#                 time.time()
#             )
#         )
#         conn.commit()
#     return score_id


# def fetch_bid_score(rfp_id: str):
#     """
#     Retrieve the most recent bid score for an rfp_id.
#     Returns None if the RFP has not been scored yet.
#     """
#     with get_db() as conn:
#         return conn.execute(
#             """
#             SELECT * FROM bid_scores
#             WHERE rfp_id = ?
#             ORDER BY scored_at DESC
#             LIMIT 1
#             """,
#             (rfp_id,)
#         ).fetchone()


# # ── Company Profile ───────────────────────────────────────────────────────────

# def get_company_profile() -> dict:
#     """
#     Retrieve the current company profile.
#     Falls back to DEFAULT_COMPANY_PROFILE if the DB row is missing.
#     """
#     with get_db() as conn:
#         row = conn.execute(
#             "SELECT profile_json FROM company_profiles WHERE profile_id = 'default'"
#         ).fetchone()
#     return json.loads(row["profile_json"]) if row else DEFAULT_COMPANY_PROFILE


# def update_company_profile(new_profile: dict) -> None:
#     """
#     Overwrite the company profile.
#     INSERT OR REPLACE handles both first insert and subsequent updates.
#     """
#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT OR REPLACE INTO company_profiles (profile_id, profile_json, updated_at)
#             VALUES ('default', ?, ?)
#             """,
#             (json.dumps(new_profile), time.time())
#         )
#         conn.commit()


# # ── Gate Decisions ────────────────────────────────────────────────────────────

# def store_gate_decision(rfp_id: str, gate: int, decision: str,
#                         reason: str = None) -> str:
#     """
#     Record a human gate decision.

#     Args:
#       rfp_id:   the RFP being decided on
#       gate:     which gate (1 = bid/no-bid, future: 2, 3, 4, 5)
#       decision: "BID" or "NO_BID"
#       reason:   optional free-text note the human typed

#     Returns the generated decision_id.

#     Called by: POST /api/decision/{rfp_id}
#     """
#     decision_id = str(uuid.uuid4())
#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT INTO gate_decisions
#                 (decision_id, rfp_id, gate, decision, reason, decided_at)
#             VALUES (?, ?, ?, ?, ?, ?)
#             """,
#             (decision_id, rfp_id, gate, decision.upper(), reason, time.time())
#         )
#         conn.commit()
#     return decision_id


# def fetch_gate_decision(rfp_id: str, gate: int = 1):
#     """
#     Retrieve the most recent human decision for an rfp_id + gate.
#     Returns None if no decision has been recorded yet.

#     Called by: GET /api/decision/{rfp_id}
#     """
#     with get_db() as conn:
#         return conn.execute(
#             """
#             SELECT * FROM gate_decisions
#             WHERE rfp_id = ? AND gate = ?
#             ORDER BY decided_at DESC
#             LIMIT 1
#             """,
#             (rfp_id, gate)
#         ).fetchone()


# # ── KB Documents ──────────────────────────────────────────────────────────────

# def store_kb_document(file_name: str, project_name: str = None,
#                       client: str = None, sector: str = None,
#                       technologies: str = None, chunk_count: int = 0) -> str:
#     """
#     Record a document that has been ingested into the FAISS knowledge base.
#     Returns the generated doc_id.

#     Called by: POST /api/kb/ingest after embeddings are stored in FAISS.
#     """
#     doc_id = str(uuid.uuid4())
#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT INTO kb_documents
#                 (doc_id, file_name, project_name, client,
#                  sector, technologies, chunk_count, ingested_at)
#             VALUES (?, ?, ?, ?, ?, ?, ?, ?)
#             """,
#             (doc_id, file_name, project_name, client,
#              sector, technologies, chunk_count, time.time())
#         )
#         conn.commit()
#     return doc_id


# def fetch_kb_documents() -> list:
#     """
#     Return all documents currently in the knowledge base.
#     Used by GET /api/kb/documents to show what's searchable.
#     """
#     with get_db() as conn:
#         rows = conn.execute(
#             "SELECT * FROM kb_documents ORDER BY ingested_at DESC"
#         ).fetchall()
#     return [dict(row) for row in rows]


# def delete_kb_document(doc_id: str) -> bool:
#     """
#     Remove a document record from the DB.
#     Note: also call kb_store.remove_doc(doc_id) to remove its vectors from FAISS.
#     Returns True if a row was deleted, False if doc_id was not found.
#     """
#     with get_db() as conn:
#         cursor = conn.execute(
#             "DELETE FROM kb_documents WHERE doc_id = ?", (doc_id,)
#         )
#         conn.commit()
#     return cursor.rowcount > 0


# def kb_document_exists(file_name: str) -> bool:
#     """
#     Check if a file has already been ingested by its filename.
#     Used to prevent duplicate ingestion of the same document.
#     """
#     with get_db() as conn:
#         row = conn.execute(
#             "SELECT 1 FROM kb_documents WHERE file_name = ?", (file_name,)
#         ).fetchone()
#     return row is not None

# """
# database/db.py
# ==============
# All database operations for the RFP automation system.

# Tables:
#   rfp_documents    — raw text + summary for every uploaded RFP
#   bid_scores       — scorer output for every rfp_id that has been scored
#   company_profiles — single-row config table for the vendor's profile
#   gate_decisions   — human Gate 1 bid/no-bid decisions with reason and timestamp
#   kb_documents               — metadata for every document ingested into the knowledge base
#   clarification_questions    — gap-based questions generated for each RFP

# Design decisions:
#   - SQLite for POC: zero setup, zero cost, file-based, works on any machine.
#   - check_same_thread=False: required because FastAPI runs handlers in a
#     thread pool separate from the main thread.
#   - row_factory=sqlite3.Row: makes query results behave like dicts so you
#     can write row["rfp_id"] instead of row[0].
#   - Every function opens and closes its own connection via get_db().
#     This avoids connection state issues across async requests.
# """

# import json
# import sqlite3
# import time
# import uuid
# from contextlib import contextmanager

# from config.settings import DB_PATH, DEFAULT_COMPANY_PROFILE


# # ── Connection manager ────────────────────────────────────────────────────────

# @contextmanager
# def get_db():
#     """
#     Context manager for SQLite connections.
#     Always closes the connection — even if an exception is raised inside
#     the with block. Use like:

#         with get_db() as conn:
#             conn.execute(...)
#             conn.commit()
#     """
#     conn = sqlite3.connect(DB_PATH, check_same_thread=False)
#     conn.row_factory = sqlite3.Row
#     try:
#         yield conn
#     finally:
#         conn.close()


# # ── Initialisation ────────────────────────────────────────────────────────────

# def init_db() -> None:
#     """
#     Create all tables if they don't exist. Safe to call on every restart
#     because of IF NOT EXISTS — existing data is never touched.
#     """
#     with get_db() as conn:

#         # Table 1 — RFP documents
#         # Stores the raw extracted text and structured summary for every RFP.
#         # raw_text is stored BEFORE any LLM calls (crash-safe).
#         # summary_json is added AFTER the 3-call pipeline completes.
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS rfp_documents (
#                 rfp_id       TEXT PRIMARY KEY,
#                 source_name  TEXT NOT NULL,
#                 raw_text     TEXT NOT NULL,
#                 summary_json TEXT,
#                 scorer_json  TEXT,
#                 content_hash TEXT,
#                 created_at   REAL NOT NULL,
#                 processed_at REAL
#             )
#         """)

#         # Table 2 — Bid scores
#         # One row per scoring call. Top-level fields duplicated as real
#         # columns for easy filtering without JSON parsing.
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS bid_scores (
#                 score_id       TEXT PRIMARY KEY,
#                 rfp_id         TEXT NOT NULL,
#                 overall_score  INTEGER NOT NULL,
#                 recommendation TEXT NOT NULL,
#                 confidence     TEXT NOT NULL,
#                 score_json     TEXT NOT NULL,
#                 scored_at      REAL NOT NULL,
#                 FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
#             )
#         """)

#         # Table 3 — Company profile
#         # Single-row table. profile_id is always "default".
#         # Use INSERT OR REPLACE to update — never INSERT a second row.
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS company_profiles (
#                 profile_id   TEXT PRIMARY KEY,
#                 profile_json TEXT NOT NULL,
#                 updated_at   REAL NOT NULL
#             )
#         """)

#         # Table 4 — Gate decisions
#         # Records the human's Gate 1 decision for every scored RFP.
#         # decision: BID | NO_BID
#         # reason:   optional free-text note from the human
#         # decided_at: unix timestamp of when the button was clicked
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS gate_decisions (
#                 decision_id  TEXT PRIMARY KEY,
#                 rfp_id       TEXT NOT NULL,
#                 gate         INTEGER NOT NULL DEFAULT 1,
#                 decision     TEXT NOT NULL,
#                 reason       TEXT,
#                 decided_at   REAL NOT NULL,
#                 FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
#             )
#         """)

#         # Table 5 — KB Documents
#         # Tracks every document ingested into the FAISS knowledge base.
#         # The actual vectors live in the FAISS index on disk.
#         # This table stores the metadata so we can display what's in the KB,
#         # filter searches by sector, and avoid re-ingesting the same file.
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS kb_documents (
#                 doc_id       TEXT PRIMARY KEY,
#                 file_name    TEXT NOT NULL,
#                 project_name TEXT,
#                 client       TEXT,
#                 sector       TEXT,
#                 technologies TEXT,
#                 chunk_count  INTEGER NOT NULL DEFAULT 0,
#                 ingested_at  REAL NOT NULL
#             )
#         """)

#         # Table 6 — Clarification Questions
#         # Stores gap-detected questions for each RFP.
#         # Generated by scanning summary JSON for missing/empty fields.
#         # Each question maps to a proposal section for Phase 3.
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS clarification_questions (
#                 question_id      TEXT PRIMARY KEY,
#                 rfp_id           TEXT NOT NULL,
#                 field            TEXT NOT NULL,
#                 question         TEXT NOT NULL,
#                 why_important    TEXT,
#                 proposal_section TEXT,
#                 priority         TEXT NOT NULL,
#                 created_at       REAL NOT NULL,
#                 FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
#             )
#         """)

#         conn.commit()


# def migrate_db() -> None:
#     """
#     Run after init_db() on every startup.
#     Checks for tables that may be missing from an older DB file
#     and creates them without touching existing data.

#     This handles the case where the server was running with an older
#     version of db.py that did not have gate_decisions or kb_documents.
#     CREATE TABLE IF NOT EXISTS is idempotent — safe to call every time.
#     """
#     with get_db() as conn:
#         # Get list of existing tables
#         existing = {
#             row[0] for row in
#             conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
#         }

#         # Add content_hash column to rfp_documents if missing (older DBs)
#         try:
#             conn.execute("ALTER TABLE rfp_documents ADD COLUMN content_hash TEXT")
#             print("[DB] Migration: added content_hash column to rfp_documents")
#         except Exception:
#             pass  # column already exists

#         # Add scorer_json column to rfp_documents if missing (older DBs)
#         try:
#             conn.execute("ALTER TABLE rfp_documents ADD COLUMN scorer_json TEXT")
#             print("[DB] Migration: added scorer_json column to rfp_documents")
#         except Exception:
#             pass  # column already exists

#         if "clarification_questions" not in existing:
#             conn.execute("""
#                 CREATE TABLE IF NOT EXISTS clarification_questions (
#                     question_id      TEXT PRIMARY KEY,
#                     rfp_id           TEXT NOT NULL,
#                     field            TEXT NOT NULL,
#                     question         TEXT NOT NULL,
#                     why_important    TEXT,
#                     proposal_section TEXT,
#                     priority         TEXT NOT NULL,
#                     created_at       REAL NOT NULL,
#                     FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
#                 )
#             """)
#             print("[DB] Migration: created clarification_questions table")
#             conn.commit()

#         if "gate_decisions" not in existing:
#             conn.execute("""
#                 CREATE TABLE IF NOT EXISTS gate_decisions (
#                     decision_id  TEXT PRIMARY KEY,
#                     rfp_id       TEXT NOT NULL,
#                     gate         INTEGER NOT NULL DEFAULT 1,
#                     decision     TEXT NOT NULL,
#                     reason       TEXT,
#                     decided_at   REAL NOT NULL,
#                     FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
#                 )
#             """)
#             print("[DB] Migration: created gate_decisions table")

#         if "kb_documents" not in existing:
#             conn.execute("""
#                 CREATE TABLE IF NOT EXISTS kb_documents (
#                     doc_id       TEXT PRIMARY KEY,
#                     file_name    TEXT NOT NULL,
#                     project_name TEXT,
#                     client       TEXT,
#                     sector       TEXT,
#                     technologies TEXT,
#                     chunk_count  INTEGER NOT NULL DEFAULT 0,
#                     ingested_at  REAL NOT NULL
#                 )
#             """)
#             print("[DB] Migration: created kb_documents table")

#         conn.commit()


# def seed_default_profile() -> None:
#     """
#     Insert the default company profile if no profile exists yet.
#     Idempotent — does nothing if a profile already exists so manual
#     updates via PUT /api/company-profile are never overwritten on restart.
#     """
#     with get_db() as conn:
#         exists = conn.execute(
#             "SELECT 1 FROM company_profiles WHERE profile_id = 'default'"
#         ).fetchone()

#         if not exists:
#             conn.execute(
#                 """
#                 INSERT INTO company_profiles (profile_id, profile_json, updated_at)
#                 VALUES ('default', ?, ?)
#                 """,
#                 (json.dumps(DEFAULT_COMPANY_PROFILE), time.time())
#             )
#             conn.commit()
#             print("[DB] Default company profile seeded")
#         else:
#             print("[DB] Company profile already exists — skipping seed")


# # ── RFP Documents ─────────────────────────────────────────────────────────────

# def store_raw_text(rfp_id: str, source_name: str, raw_text: str,
#                    content_hash: str = None) -> None:
#     """
#     Persist raw extracted text immediately after extraction.
#     content_hash is a SHA-256 of the raw text used for deduplication.
#     Called BEFORE any LLM calls — if the pipeline fails mid-way,
#     the source text is already safe and can be reprocessed.
#     """
#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT INTO rfp_documents
#                 (rfp_id, source_name, raw_text, content_hash, created_at)
#             VALUES (?, ?, ?, ?, ?)
#             """,
#             (rfp_id, source_name, raw_text, content_hash, time.time())
#         )
#         conn.commit()


# def fetch_rfp_by_hash(content_hash: str):
#     """
#     Look up an existing RFP by its content hash.
#     Returns the stored row if this exact document has been analysed before,
#     or None if this is a new document.
#     Used for deduplication — same file upload returns same rfp_id.
#     """
#     with get_db() as conn:
#         return conn.execute(
#             """
#             SELECT * FROM rfp_documents
#             WHERE content_hash = ? AND summary_json IS NOT NULL
#             ORDER BY created_at DESC
#             LIMIT 1
#             """,
#             (content_hash,)
#         ).fetchone()


# def store_summary(rfp_id: str, summary: dict) -> None:
#     """
#     Update the existing row with the completed summary JSON.
#     Called after all 3 LLM calls succeed and the output is validated.
#     """
#     with get_db() as conn:
#         conn.execute(
#             """
#             UPDATE rfp_documents
#             SET summary_json = ?, processed_at = ?
#             WHERE rfp_id = ?
#             """,
#             (json.dumps(summary), time.time(), rfp_id)
#         )
#         conn.commit()


# def store_scorer_input(rfp_id: str, scorer_input: dict) -> None:
#     """
#     Store the scorer_input JSON extracted by the analyser.
#     This is separate from summary_json — it contains verbatim clause
#     extractions specifically designed for the bid scorer to read.
#     Called at the same time as store_summary after Call 3 completes.
#     """
#     with get_db() as conn:
#         conn.execute(
#             """
#             UPDATE rfp_documents
#             SET scorer_json = ?
#             WHERE rfp_id = ?
#             """,
#             (json.dumps(scorer_input), rfp_id)
#         )
#         conn.commit()


# def fetch_scorer_input(rfp_id: str):
#     """
#     Retrieve scorer_input JSON for a given rfp_id.
#     Returns None if not yet extracted.
#     Called by: POST /api/score/{rfp_id}
#     """
#     with get_db() as conn:
#         row = conn.execute(
#             "SELECT scorer_json FROM rfp_documents WHERE rfp_id = ?",
#             (rfp_id,)
#         ).fetchone()
#     if row and row["scorer_json"]:
#         return json.loads(row["scorer_json"])
#     return None


# def fetch_rfp(rfp_id: str):
#     """Retrieve a full RFP record by ID. Returns None if not found."""
#     with get_db() as conn:
#         return conn.execute(
#             "SELECT * FROM rfp_documents WHERE rfp_id = ?", (rfp_id,)
#         ).fetchone()


# # ── Bid Scores ────────────────────────────────────────────────────────────────

# def store_bid_score(rfp_id: str, score_data: dict) -> str:
#     """
#     Persist scorer output to bid_scores table.
#     Returns the generated score_id.
#     """
#     score_id = str(uuid.uuid4())
#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT INTO bid_scores
#                 (score_id, rfp_id, overall_score, recommendation,
#                  confidence, score_json, scored_at)
#             VALUES (?, ?, ?, ?, ?, ?, ?)
#             """,
#             (
#                 score_id, rfp_id,
#                 score_data.get("overall_score", 0),
#                 score_data.get("recommendation", "REVIEW"),
#                 score_data.get("confidence", "LOW"),
#                 json.dumps(score_data),
#                 time.time()
#             )
#         )
#         conn.commit()
#     return score_id


# def fetch_bid_score(rfp_id: str):
#     """
#     Retrieve the most recent bid score for an rfp_id.
#     Returns None if the RFP has not been scored yet.
#     """
#     with get_db() as conn:
#         return conn.execute(
#             """
#             SELECT * FROM bid_scores
#             WHERE rfp_id = ?
#             ORDER BY scored_at DESC
#             LIMIT 1
#             """,
#             (rfp_id,)
#         ).fetchone()


# # ── Company Profile ───────────────────────────────────────────────────────────

# def get_company_profile() -> dict:
#     """
#     Retrieve the current company profile.
#     Falls back to DEFAULT_COMPANY_PROFILE if the DB row is missing.
#     """
#     with get_db() as conn:
#         row = conn.execute(
#             "SELECT profile_json FROM company_profiles WHERE profile_id = 'default'"
#         ).fetchone()
#     return json.loads(row["profile_json"]) if row else DEFAULT_COMPANY_PROFILE


# def update_company_profile(new_profile: dict) -> None:
#     """
#     Overwrite the company profile.
#     INSERT OR REPLACE handles both first insert and subsequent updates.
#     """
#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT OR REPLACE INTO company_profiles (profile_id, profile_json, updated_at)
#             VALUES ('default', ?, ?)
#             """,
#             (json.dumps(new_profile), time.time())
#         )
#         conn.commit()


# # ── Gate Decisions ────────────────────────────────────────────────────────────

# def store_gate_decision(rfp_id: str, gate: int, decision: str,
#                         reason: str = None) -> str:
#     """
#     Record a human gate decision.

#     Args:
#       rfp_id:   the RFP being decided on
#       gate:     which gate (1 = bid/no-bid, future: 2, 3, 4, 5)
#       decision: "BID" or "NO_BID"
#       reason:   optional free-text note the human typed

#     Returns the generated decision_id.

#     Called by: POST /api/decision/{rfp_id}
#     """
#     decision_id = str(uuid.uuid4())
#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT INTO gate_decisions
#                 (decision_id, rfp_id, gate, decision, reason, decided_at)
#             VALUES (?, ?, ?, ?, ?, ?)
#             """,
#             (decision_id, rfp_id, gate, decision.upper(), reason, time.time())
#         )
#         conn.commit()
#     return decision_id


# def fetch_gate_decision(rfp_id: str, gate: int = 1):
#     """
#     Retrieve the most recent human decision for an rfp_id + gate.
#     Returns None if no decision has been recorded yet.

#     Called by: GET /api/decision/{rfp_id}
#     """
#     with get_db() as conn:
#         return conn.execute(
#             """
#             SELECT * FROM gate_decisions
#             WHERE rfp_id = ? AND gate = ?
#             ORDER BY decided_at DESC
#             LIMIT 1
#             """,
#             (rfp_id, gate)
#         ).fetchone()


# # ── KB Documents ──────────────────────────────────────────────────────────────

# def store_kb_document(file_name: str, project_name: str = None,
#                       client: str = None, sector: str = None,
#                       technologies: str = None, chunk_count: int = 0) -> str:
#     """
#     Record a document that has been ingested into the FAISS knowledge base.
#     Returns the generated doc_id.

#     Called by: POST /api/kb/ingest after embeddings are stored in FAISS.
#     """
#     doc_id = str(uuid.uuid4())
#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT INTO kb_documents
#                 (doc_id, file_name, project_name, client,
#                  sector, technologies, chunk_count, ingested_at)
#             VALUES (?, ?, ?, ?, ?, ?, ?, ?)
#             """,
#             (doc_id, file_name, project_name, client,
#              sector, technologies, chunk_count, time.time())
#         )
#         conn.commit()
#     return doc_id


# def fetch_kb_documents() -> list:
#     """
#     Return all documents currently in the knowledge base.
#     Used by GET /api/kb/documents to show what's searchable.
#     """
#     with get_db() as conn:
#         rows = conn.execute(
#             "SELECT * FROM kb_documents ORDER BY ingested_at DESC"
#         ).fetchall()
#     return [dict(row) for row in rows]


# def delete_kb_document(doc_id: str) -> bool:
#     """
#     Remove a document record from the DB.
#     Note: also call kb_store.remove_doc(doc_id) to remove its vectors from FAISS.
#     Returns True if a row was deleted, False if doc_id was not found.
#     """
#     with get_db() as conn:
#         cursor = conn.execute(
#             "DELETE FROM kb_documents WHERE doc_id = ?", (doc_id,)
#         )
#         conn.commit()
#     return cursor.rowcount > 0


# def kb_document_exists(file_name: str) -> bool:
#     """
#     Check if a file has already been ingested by its filename.
#     Used to prevent duplicate ingestion of the same document.
#     """
#     with get_db() as conn:
#         row = conn.execute(
#             "SELECT 1 FROM kb_documents WHERE file_name = ?", (file_name,)
#         ).fetchone()
#     return row is not None


# # ── Clarification Questions ───────────────────────────────────────────────────

# def store_clarification_questions(rfp_id: str, questions: list) -> int:
#     """
#     Store a list of clarification questions for an RFP.
#     Deletes any existing questions for this rfp_id before inserting
#     so re-running the generator always produces a fresh clean set.
#     Returns the number of questions stored.
#     """
#     with get_db() as conn:
#         conn.execute(
#             "DELETE FROM clarification_questions WHERE rfp_id = ?", (rfp_id,)
#         )
#         for q in questions:
#             conn.execute(
#                 """
#                 INSERT INTO clarification_questions
#                     (question_id, rfp_id, field, question,
#                      why_important, proposal_section, priority, created_at)
#                 VALUES (?, ?, ?, ?, ?, ?, ?, ?)
#                 """,
#                 (
#                     str(uuid.uuid4()), rfp_id,
#                     q.get("field", ""),
#                     q.get("question", ""),
#                     q.get("why_important", ""),
#                     q.get("proposal_section", ""),
#                     q.get("priority", "MEDIUM"),
#                     time.time()
#                 )
#             )
#         conn.commit()
#     return len(questions)


# def fetch_clarification_questions(rfp_id: str) -> list:
#     """
#     Retrieve all clarification questions for an RFP.
#     Returns empty list if none generated yet.
#     """
#     with get_db() as conn:
#         rows = conn.execute(
#             """
#             SELECT * FROM clarification_questions
#             WHERE rfp_id = ?
#             ORDER BY
#                 CASE priority
#                     WHEN 'HIGH'   THEN 1
#                     WHEN 'MEDIUM' THEN 2
#                     WHEN 'LOW'    THEN 3
#                     ELSE 4
#                 END,
#                 created_at
#             """,
#             (rfp_id,)
#         ).fetchall()
#     return [dict(row) for row in rows]

# """
# database/db.py
# ==============
# All database operations for the RFP automation system.

# Tables:
#   rfp_documents    — raw text + summary for every uploaded RFP
#   bid_scores       — scorer output for every rfp_id that has been scored
#   company_profiles — single-row config table for the vendor's profile
#   gate_decisions   — human Gate 1 bid/no-bid decisions with reason and timestamp
#   kb_documents               — metadata for every document ingested into the knowledge base
#   clarification_questions    — gap-based questions generated for each RFP
#   pricing_estimates          — pricing table output from the Pricing Estimator agent

# Design decisions:
#   - SQLite for POC: zero setup, zero cost, file-based, works on any machine.
#   - check_same_thread=False: required because FastAPI runs handlers in a
#     thread pool separate from the main thread.
#   - row_factory=sqlite3.Row: makes query results behave like dicts so you
#     can write row["rfp_id"] instead of row[0].
#   - Every function opens and closes its own connection via get_db().
#     This avoids connection state issues across async requests.
# """

# import json
# import sqlite3
# import time
# import uuid
# from contextlib import contextmanager

# from config.settings import DB_PATH, DEFAULT_COMPANY_PROFILE


# # ── Connection manager ────────────────────────────────────────────────────────

# @contextmanager
# def get_db():
#     """
#     Context manager for SQLite connections.
#     Always closes the connection — even if an exception is raised inside
#     the with block. Use like:

#         with get_db() as conn:
#             conn.execute(...)
#             conn.commit()
#     """
#     conn = sqlite3.connect(DB_PATH, check_same_thread=False)
#     conn.row_factory = sqlite3.Row
#     try:
#         yield conn
#     finally:
#         conn.close()


# # ── Initialisation ────────────────────────────────────────────────────────────

# def init_db() -> None:
#     """
#     Create all tables if they don't exist. Safe to call on every restart
#     because of IF NOT EXISTS — existing data is never touched.
#     """
#     with get_db() as conn:

#         # Table 1 — RFP documents
#         # Stores the raw extracted text and structured summary for every RFP.
#         # raw_text is stored BEFORE any LLM calls (crash-safe).
#         # summary_json is added AFTER the 3-call pipeline completes.
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS rfp_documents (
#                 rfp_id       TEXT PRIMARY KEY,
#                 source_name  TEXT NOT NULL,
#                 raw_text     TEXT NOT NULL,
#                 summary_json TEXT,
#                 scorer_json  TEXT,
#                 content_hash TEXT,
#                 created_at   REAL NOT NULL,
#                 processed_at REAL
#             )
#         """)

#         # Table 2 — Bid scores
#         # One row per scoring call. Top-level fields duplicated as real
#         # columns for easy filtering without JSON parsing.
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS bid_scores (
#                 score_id       TEXT PRIMARY KEY,
#                 rfp_id         TEXT NOT NULL,
#                 overall_score  INTEGER NOT NULL,
#                 recommendation TEXT NOT NULL,
#                 confidence     TEXT NOT NULL,
#                 score_json     TEXT NOT NULL,
#                 scored_at      REAL NOT NULL,
#                 FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
#             )
#         """)

#         # Table 3 — Company profile
#         # Single-row table. profile_id is always "default".
#         # Use INSERT OR REPLACE to update — never INSERT a second row.
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS company_profiles (
#                 profile_id   TEXT PRIMARY KEY,
#                 profile_json TEXT NOT NULL,
#                 updated_at   REAL NOT NULL
#             )
#         """)

#         # Table 4 — Gate decisions
#         # Records the human's Gate 1 decision for every scored RFP.
#         # decision: BID | NO_BID
#         # reason:   optional free-text note from the human
#         # decided_at: unix timestamp of when the button was clicked
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS gate_decisions (
#                 decision_id  TEXT PRIMARY KEY,
#                 rfp_id       TEXT NOT NULL,
#                 gate         INTEGER NOT NULL DEFAULT 1,
#                 decision     TEXT NOT NULL,
#                 reason       TEXT,
#                 decided_at   REAL NOT NULL,
#                 FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
#             )
#         """)

#         # Table 5 — KB Documents
#         # Tracks every document ingested into the FAISS knowledge base.
#         # The actual vectors live in the FAISS index on disk.
#         # This table stores the metadata so we can display what's in the KB,
#         # filter searches by sector, and avoid re-ingesting the same file.
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS kb_documents (
#                 doc_id       TEXT PRIMARY KEY,
#                 file_name    TEXT NOT NULL,
#                 project_name TEXT,
#                 client       TEXT,
#                 sector       TEXT,
#                 technologies TEXT,
#                 chunk_count  INTEGER NOT NULL DEFAULT 0,
#                 ingested_at  REAL NOT NULL
#             )
#         """)

#         # Table 6 — Clarification Questions
#         # Stores gap-detected questions for each RFP.
#         # Generated by scanning summary JSON for missing/empty fields.
#         # Each question maps to a proposal section for Phase 3.
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS clarification_questions (
#                 question_id      TEXT PRIMARY KEY,
#                 rfp_id           TEXT NOT NULL,
#                 field            TEXT NOT NULL,
#                 question         TEXT NOT NULL,
#                 why_important    TEXT,
#                 proposal_section TEXT,
#                 priority         TEXT NOT NULL,
#                 created_at       REAL NOT NULL,
#                 FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
#             )
#         """)

#         # Table 7 — Pricing Estimates
#         # Stores the output of the Pricing Estimator agent.
#         # One row per pricing run per rfp_id.
#         # Most recent row is the active estimate.
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS pricing_estimates (
#                 estimate_id    TEXT PRIMARY KEY,
#                 rfp_id         TEXT NOT NULL,
#                 pricing_json   TEXT NOT NULL,
#                 grand_total_inr INTEGER,
#                 created_at     REAL NOT NULL,
#                 FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
#             )
#         """)

#         conn.commit()


# def migrate_db() -> None:
#     """
#     Run after init_db() on every startup.
#     Checks for tables that may be missing from an older DB file
#     and creates them without touching existing data.

#     This handles the case where the server was running with an older
#     version of db.py that did not have gate_decisions or kb_documents.
#     CREATE TABLE IF NOT EXISTS is idempotent — safe to call every time.
#     """
#     with get_db() as conn:
#         # Get list of existing tables
#         existing = {
#             row[0] for row in
#             conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
#         }

#         # Add content_hash column to rfp_documents if missing (older DBs)
#         try:
#             conn.execute("ALTER TABLE rfp_documents ADD COLUMN content_hash TEXT")
#             print("[DB] Migration: added content_hash column to rfp_documents")
#         except Exception:
#             pass  # column already exists

#         # Add scorer_json column to rfp_documents if missing (older DBs)
#         try:
#             conn.execute("ALTER TABLE rfp_documents ADD COLUMN scorer_json TEXT")
#             print("[DB] Migration: added scorer_json column to rfp_documents")
#         except Exception:
#             pass  # column already exists

#         if "pricing_estimates" not in existing:
#             conn.execute("""
#                 CREATE TABLE IF NOT EXISTS pricing_estimates (
#                     estimate_id    TEXT PRIMARY KEY,
#                     rfp_id         TEXT NOT NULL,
#                     pricing_json   TEXT NOT NULL,
#                     grand_total_inr INTEGER,
#                     created_at     REAL NOT NULL,
#                     FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
#                 )
#             """)
#             print("[DB] Migration: created pricing_estimates table")
#             conn.commit()

#         if "clarification_questions" not in existing:
#             conn.execute("""
#                 CREATE TABLE IF NOT EXISTS clarification_questions (
#                     question_id      TEXT PRIMARY KEY,
#                     rfp_id           TEXT NOT NULL,
#                     field            TEXT NOT NULL,
#                     question         TEXT NOT NULL,
#                     why_important    TEXT,
#                     proposal_section TEXT,
#                     priority         TEXT NOT NULL,
#                     created_at       REAL NOT NULL,
#                     FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
#                 )
#             """)
#             print("[DB] Migration: created clarification_questions table")
#             conn.commit()

#         if "gate_decisions" not in existing:
#             conn.execute("""
#                 CREATE TABLE IF NOT EXISTS gate_decisions (
#                     decision_id  TEXT PRIMARY KEY,
#                     rfp_id       TEXT NOT NULL,
#                     gate         INTEGER NOT NULL DEFAULT 1,
#                     decision     TEXT NOT NULL,
#                     reason       TEXT,
#                     decided_at   REAL NOT NULL,
#                     FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
#                 )
#             """)
#             print("[DB] Migration: created gate_decisions table")

#         if "kb_documents" not in existing:
#             conn.execute("""
#                 CREATE TABLE IF NOT EXISTS kb_documents (
#                     doc_id       TEXT PRIMARY KEY,
#                     file_name    TEXT NOT NULL,
#                     project_name TEXT,
#                     client       TEXT,
#                     sector       TEXT,
#                     technologies TEXT,
#                     chunk_count  INTEGER NOT NULL DEFAULT 0,
#                     ingested_at  REAL NOT NULL
#                 )
#             """)
#             print("[DB] Migration: created kb_documents table")

#         conn.commit()


# def seed_default_profile() -> None:
#     """
#     Insert the default company profile if no profile exists yet.
#     Idempotent — does nothing if a profile already exists so manual
#     updates via PUT /api/company-profile are never overwritten on restart.
#     """
#     with get_db() as conn:
#         exists = conn.execute(
#             "SELECT 1 FROM company_profiles WHERE profile_id = 'default'"
#         ).fetchone()

#         if not exists:
#             conn.execute(
#                 """
#                 INSERT INTO company_profiles (profile_id, profile_json, updated_at)
#                 VALUES ('default', ?, ?)
#                 """,
#                 (json.dumps(DEFAULT_COMPANY_PROFILE), time.time())
#             )
#             conn.commit()
#             print("[DB] Default company profile seeded")
#         else:
#             print("[DB] Company profile already exists — skipping seed")


# # ── RFP Documents ─────────────────────────────────────────────────────────────

# def store_raw_text(rfp_id: str, source_name: str, raw_text: str,
#                    content_hash: str = None) -> None:
#     """
#     Persist raw extracted text immediately after extraction.
#     content_hash is a SHA-256 of the raw text used for deduplication.
#     Called BEFORE any LLM calls — if the pipeline fails mid-way,
#     the source text is already safe and can be reprocessed.
#     """
#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT INTO rfp_documents
#                 (rfp_id, source_name, raw_text, content_hash, created_at)
#             VALUES (?, ?, ?, ?, ?)
#             """,
#             (rfp_id, source_name, raw_text, content_hash, time.time())
#         )
#         conn.commit()


# def fetch_rfp_by_hash(content_hash: str):
#     """
#     Look up an existing RFP by its content hash.
#     Returns the stored row if this exact document has been analysed before,
#     or None if this is a new document.
#     Used for deduplication — same file upload returns same rfp_id.
#     """
#     with get_db() as conn:
#         return conn.execute(
#             """
#             SELECT * FROM rfp_documents
#             WHERE content_hash = ? AND summary_json IS NOT NULL
#             ORDER BY created_at DESC
#             LIMIT 1
#             """,
#             (content_hash,)
#         ).fetchone()


# def store_summary(rfp_id: str, summary: dict) -> None:
#     """
#     Update the existing row with the completed summary JSON.
#     Called after all 3 LLM calls succeed and the output is validated.
#     """
#     with get_db() as conn:
#         conn.execute(
#             """
#             UPDATE rfp_documents
#             SET summary_json = ?, processed_at = ?
#             WHERE rfp_id = ?
#             """,
#             (json.dumps(summary), time.time(), rfp_id)
#         )
#         conn.commit()


# def store_scorer_input(rfp_id: str, scorer_input: dict) -> None:
#     """
#     Store the scorer_input JSON extracted by the analyser.
#     This is separate from summary_json — it contains verbatim clause
#     extractions specifically designed for the bid scorer to read.
#     Called at the same time as store_summary after Call 3 completes.
#     """
#     with get_db() as conn:
#         conn.execute(
#             """
#             UPDATE rfp_documents
#             SET scorer_json = ?
#             WHERE rfp_id = ?
#             """,
#             (json.dumps(scorer_input), rfp_id)
#         )
#         conn.commit()


# def fetch_scorer_input(rfp_id: str):
#     """
#     Retrieve scorer_input JSON for a given rfp_id.
#     Returns None if not yet extracted.
#     Called by: POST /api/score/{rfp_id}
#     """
#     with get_db() as conn:
#         row = conn.execute(
#             "SELECT scorer_json FROM rfp_documents WHERE rfp_id = ?",
#             (rfp_id,)
#         ).fetchone()
#     if row and row["scorer_json"]:
#         return json.loads(row["scorer_json"])
#     return None


# def fetch_rfp(rfp_id: str):
#     """Retrieve a full RFP record by ID. Returns None if not found."""
#     with get_db() as conn:
#         return conn.execute(
#             "SELECT * FROM rfp_documents WHERE rfp_id = ?", (rfp_id,)
#         ).fetchone()


# # ── Bid Scores ────────────────────────────────────────────────────────────────

# def store_bid_score(rfp_id: str, score_data: dict) -> str:
#     """
#     Persist scorer output to bid_scores table.
#     Returns the generated score_id.
#     """
#     score_id = str(uuid.uuid4())
#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT INTO bid_scores
#                 (score_id, rfp_id, overall_score, recommendation,
#                  confidence, score_json, scored_at)
#             VALUES (?, ?, ?, ?, ?, ?, ?)
#             """,
#             (
#                 score_id, rfp_id,
#                 score_data.get("overall_score", 0),
#                 score_data.get("recommendation", "REVIEW"),
#                 score_data.get("confidence", "LOW"),
#                 json.dumps(score_data),
#                 time.time()
#             )
#         )
#         conn.commit()
#     return score_id


# def fetch_bid_score(rfp_id: str):
#     """
#     Retrieve the most recent bid score for an rfp_id.
#     Returns None if the RFP has not been scored yet.
#     """
#     with get_db() as conn:
#         return conn.execute(
#             """
#             SELECT * FROM bid_scores
#             WHERE rfp_id = ?
#             ORDER BY scored_at DESC
#             LIMIT 1
#             """,
#             (rfp_id,)
#         ).fetchone()


# # ── Company Profile ───────────────────────────────────────────────────────────

# def get_company_profile() -> dict:
#     """
#     Retrieve the current company profile.
#     Falls back to DEFAULT_COMPANY_PROFILE if the DB row is missing.
#     """
#     with get_db() as conn:
#         row = conn.execute(
#             "SELECT profile_json FROM company_profiles WHERE profile_id = 'default'"
#         ).fetchone()
#     return json.loads(row["profile_json"]) if row else DEFAULT_COMPANY_PROFILE


# def update_company_profile(new_profile: dict) -> None:
#     """
#     Overwrite the company profile.
#     INSERT OR REPLACE handles both first insert and subsequent updates.
#     """
#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT OR REPLACE INTO company_profiles (profile_id, profile_json, updated_at)
#             VALUES ('default', ?, ?)
#             """,
#             (json.dumps(new_profile), time.time())
#         )
#         conn.commit()


# # ── Gate Decisions ────────────────────────────────────────────────────────────

# def store_gate_decision(rfp_id: str, gate: int, decision: str,
#                         reason: str = None) -> str:
#     """
#     Record a human gate decision.

#     Args:
#       rfp_id:   the RFP being decided on
#       gate:     which gate (1 = bid/no-bid, future: 2, 3, 4, 5)
#       decision: "BID" or "NO_BID"
#       reason:   optional free-text note the human typed

#     Returns the generated decision_id.

#     Called by: POST /api/decision/{rfp_id}
#     """
#     decision_id = str(uuid.uuid4())
#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT INTO gate_decisions
#                 (decision_id, rfp_id, gate, decision, reason, decided_at)
#             VALUES (?, ?, ?, ?, ?, ?)
#             """,
#             (decision_id, rfp_id, gate, decision.upper(), reason, time.time())
#         )
#         conn.commit()
#     return decision_id


# def fetch_gate_decision(rfp_id: str, gate: int = 1):
#     """
#     Retrieve the most recent human decision for an rfp_id + gate.
#     Returns None if no decision has been recorded yet.

#     Called by: GET /api/decision/{rfp_id}
#     """
#     with get_db() as conn:
#         return conn.execute(
#             """
#             SELECT * FROM gate_decisions
#             WHERE rfp_id = ? AND gate = ?
#             ORDER BY decided_at DESC
#             LIMIT 1
#             """,
#             (rfp_id, gate)
#         ).fetchone()


# # ── KB Documents ──────────────────────────────────────────────────────────────

# def store_kb_document(file_name: str, project_name: str = None,
#                       client: str = None, sector: str = None,
#                       technologies: str = None, chunk_count: int = 0) -> str:
#     """
#     Record a document that has been ingested into the FAISS knowledge base.
#     Returns the generated doc_id.

#     Called by: POST /api/kb/ingest after embeddings are stored in FAISS.
#     """
#     doc_id = str(uuid.uuid4())
#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT INTO kb_documents
#                 (doc_id, file_name, project_name, client,
#                  sector, technologies, chunk_count, ingested_at)
#             VALUES (?, ?, ?, ?, ?, ?, ?, ?)
#             """,
#             (doc_id, file_name, project_name, client,
#              sector, technologies, chunk_count, time.time())
#         )
#         conn.commit()
#     return doc_id


# def fetch_kb_documents() -> list:
#     """
#     Return all documents currently in the knowledge base.
#     Used by GET /api/kb/documents to show what's searchable.
#     """
#     with get_db() as conn:
#         rows = conn.execute(
#             "SELECT * FROM kb_documents ORDER BY ingested_at DESC"
#         ).fetchall()
#     return [dict(row) for row in rows]


# def delete_kb_document(doc_id: str) -> bool:
#     """
#     Remove a document record from the DB.
#     Note: also call kb_store.remove_doc(doc_id) to remove its vectors from FAISS.
#     Returns True if a row was deleted, False if doc_id was not found.
#     """
#     with get_db() as conn:
#         cursor = conn.execute(
#             "DELETE FROM kb_documents WHERE doc_id = ?", (doc_id,)
#         )
#         conn.commit()
#     return cursor.rowcount > 0


# def kb_document_exists(file_name: str) -> bool:
#     """
#     Check if a file has already been ingested by its filename.
#     Used to prevent duplicate ingestion of the same document.
#     """
#     with get_db() as conn:
#         row = conn.execute(
#             "SELECT 1 FROM kb_documents WHERE file_name = ?", (file_name,)
#         ).fetchone()
#     return row is not None


# # ── Clarification Questions ───────────────────────────────────────────────────

# def store_clarification_questions(rfp_id: str, questions: list) -> int:
#     """
#     Store a list of clarification questions for an RFP.
#     Deletes any existing questions for this rfp_id before inserting
#     so re-running the generator always produces a fresh clean set.
#     Returns the number of questions stored.
#     """
#     with get_db() as conn:
#         conn.execute(
#             "DELETE FROM clarification_questions WHERE rfp_id = ?", (rfp_id,)
#         )
#         for q in questions:
#             conn.execute(
#                 """
#                 INSERT INTO clarification_questions
#                     (question_id, rfp_id, field, question,
#                      why_important, proposal_section, priority, created_at)
#                 VALUES (?, ?, ?, ?, ?, ?, ?, ?)
#                 """,
#                 (
#                     str(uuid.uuid4()), rfp_id,
#                     q.get("field", ""),
#                     q.get("question", ""),
#                     q.get("why_important", ""),
#                     q.get("proposal_section", ""),
#                     q.get("priority", "MEDIUM"),
#                     time.time()
#                 )
#             )
#         conn.commit()
#     return len(questions)


# def fetch_clarification_questions(rfp_id: str) -> list:
#     """
#     Retrieve all clarification questions for an RFP.
#     Returns empty list if none generated yet.
#     """
#     with get_db() as conn:
#         rows = conn.execute(
#             """
#             SELECT * FROM clarification_questions
#             WHERE rfp_id = ?
#             ORDER BY
#                 CASE priority
#                     WHEN 'HIGH'   THEN 1
#                     WHEN 'MEDIUM' THEN 2
#                     WHEN 'LOW'    THEN 3
#                     ELSE 4
#                 END,
#                 created_at
#             """,
#             (rfp_id,)
#         ).fetchall()
#     return [dict(row) for row in rows]


# # ── Pricing Estimates ─────────────────────────────────────────────────────────

# def store_pricing_estimate(rfp_id: str, pricing_data: dict) -> str:
#     """
#     Store a pricing estimate for an RFP.
#     Returns the generated estimate_id.
#     Called by: POST /api/price/{rfp_id}
#     """
#     estimate_id     = str(uuid.uuid4())
#     grand_total_inr = pricing_data.get("summary", {}).get("grand_total_inr", 0)

#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT INTO pricing_estimates
#                 (estimate_id, rfp_id, pricing_json, grand_total_inr, created_at)
#             VALUES (?, ?, ?, ?, ?)
#             """,
#             (estimate_id, rfp_id, json.dumps(pricing_data),
#              grand_total_inr, time.time())
#         )
#         conn.commit()
#     return estimate_id


# def fetch_pricing_estimate(rfp_id: str):
#     """
#     Fetch the most recent pricing estimate for an RFP.
#     Returns None if not yet estimated.
#     Called by: GET /api/price/{rfp_id}
#     """
#     with get_db() as conn:
#         row = conn.execute(
#             """
#             SELECT * FROM pricing_estimates
#             WHERE rfp_id = ?
#             ORDER BY created_at DESC
#             LIMIT 1
#             """,
#             (rfp_id,)
#         ).fetchone()
#     if row:
#         result = dict(row)
#         result["pricing_data"] = json.loads(result["pricing_json"])
#         return result
#     return None

# """
# database/db.py
# ==============
# All database operations for the RFP automation system.

# Tables:
#   rfp_documents    — raw text + summary for every uploaded RFP
#   bid_scores       — scorer output for every rfp_id that has been scored
#   company_profiles — single-row config table for the vendor's profile
#   gate_decisions   — human Gate 1 bid/no-bid decisions with reason and timestamp
#   kb_documents               — metadata for every document ingested into the knowledge base
#   clarification_questions    — gap-based questions generated for each RFP
#   pricing_estimates          — pricing table output from the Pricing Estimator agent

# Design decisions:
#   - SQLite for POC: zero setup, zero cost, file-based, works on any machine.
#   - check_same_thread=False: required because FastAPI runs handlers in a
#     thread pool separate from the main thread.
#   - row_factory=sqlite3.Row: makes query results behave like dicts so you
#     can write row["rfp_id"] instead of row[0].
#   - Every function opens and closes its own connection via get_db().
#     This avoids connection state issues across async requests.
# """

# import json
# import sqlite3
# import time
# import uuid
# from contextlib import contextmanager

# from config.settings import DB_PATH, DEFAULT_COMPANY_PROFILE


# # ── Connection manager ────────────────────────────────────────────────────────

# @contextmanager
# def get_db():
#     """
#     Context manager for SQLite connections.
#     Always closes the connection — even if an exception is raised inside
#     the with block. Use like:

#         with get_db() as conn:
#             conn.execute(...)
#             conn.commit()
#     """
#     conn = sqlite3.connect(DB_PATH, check_same_thread=False)
#     conn.row_factory = sqlite3.Row
#     try:
#         yield conn
#     finally:
#         conn.close()


# # ── Initialisation ────────────────────────────────────────────────────────────

# def init_db() -> None:
#     """
#     Create all tables if they don't exist. Safe to call on every restart
#     because of IF NOT EXISTS — existing data is never touched.
#     """
#     with get_db() as conn:

#         # Table 1 — RFP documents
#         # Stores the raw extracted text and structured summary for every RFP.
#         # raw_text is stored BEFORE any LLM calls (crash-safe).
#         # summary_json is added AFTER the 3-call pipeline completes.
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS rfp_documents (
#                 rfp_id       TEXT PRIMARY KEY,
#                 source_name  TEXT NOT NULL,
#                 raw_text     TEXT NOT NULL,
#                 summary_json TEXT,
#                 scorer_json  TEXT,
#                 content_hash TEXT,
#                 created_at   REAL NOT NULL,
#                 processed_at REAL
#             )
#         """)

#         # Table 2 — Bid scores
#         # One row per scoring call. Top-level fields duplicated as real
#         # columns for easy filtering without JSON parsing.
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS bid_scores (
#                 score_id       TEXT PRIMARY KEY,
#                 rfp_id         TEXT NOT NULL,
#                 overall_score  INTEGER NOT NULL,
#                 recommendation TEXT NOT NULL,
#                 confidence     TEXT NOT NULL,
#                 score_json     TEXT NOT NULL,
#                 scored_at      REAL NOT NULL,
#                 FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
#             )
#         """)

#         # Table 3 — Company profile
#         # Single-row table. profile_id is always "default".
#         # Use INSERT OR REPLACE to update — never INSERT a second row.
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS company_profiles (
#                 profile_id   TEXT PRIMARY KEY,
#                 profile_json TEXT NOT NULL,
#                 updated_at   REAL NOT NULL
#             )
#         """)

#         # Table 4 — Gate decisions
#         # Records the human's Gate 1 decision for every scored RFP.
#         # decision: BID | NO_BID
#         # reason:   optional free-text note from the human
#         # decided_at: unix timestamp of when the button was clicked
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS gate_decisions (
#                 decision_id  TEXT PRIMARY KEY,
#                 rfp_id       TEXT NOT NULL,
#                 gate         INTEGER NOT NULL DEFAULT 1,
#                 decision     TEXT NOT NULL,
#                 reason       TEXT,
#                 decided_at   REAL NOT NULL,
#                 FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
#             )
#         """)

#         # Table 5 — KB Documents
#         # Tracks every document ingested into the FAISS knowledge base.
#         # The actual vectors live in the FAISS index on disk.
#         # This table stores the metadata so we can display what's in the KB,
#         # filter searches by sector, and avoid re-ingesting the same file.
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS kb_documents (
#                 doc_id       TEXT PRIMARY KEY,
#                 file_name    TEXT NOT NULL,
#                 project_name TEXT,
#                 client       TEXT,
#                 sector       TEXT,
#                 technologies TEXT,
#                 chunk_count  INTEGER NOT NULL DEFAULT 0,
#                 ingested_at  REAL NOT NULL
#             )
#         """)

#         # Table 6 — Clarification Questions
#         # Stores gap-detected questions for each RFP.
#         # Generated by scanning summary JSON for missing/empty fields.
#         # Each question maps to a proposal section for Phase 3.
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS clarification_questions (
#                 question_id      TEXT PRIMARY KEY,
#                 rfp_id           TEXT NOT NULL,
#                 field            TEXT NOT NULL,
#                 question         TEXT NOT NULL,
#                 why_important    TEXT,
#                 proposal_section TEXT,
#                 priority         TEXT NOT NULL,
#                 created_at       REAL NOT NULL,
#                 FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
#             )
#         """)

#         # Table 7 — Pricing Estimates
#         # Stores the output of the Pricing Estimator agent.
#         # One row per pricing run per rfp_id.
#         # Most recent row is the active estimate.
#         conn.execute("""
#             CREATE TABLE IF NOT EXISTS pricing_estimates (
#                 estimate_id    TEXT PRIMARY KEY,
#                 rfp_id         TEXT NOT NULL,
#                 pricing_json   TEXT NOT NULL,
#                 grand_total_inr INTEGER,
#                 created_at     REAL NOT NULL,
#                 FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
#             )
#         """)

#         conn.commit()


# def migrate_db() -> None:
#     """
#     Run after init_db() on every startup.
#     Checks for tables that may be missing from an older DB file
#     and creates them without touching existing data.

#     This handles the case where the server was running with an older
#     version of db.py that did not have gate_decisions or kb_documents.
#     CREATE TABLE IF NOT EXISTS is idempotent — safe to call every time.
#     """
#     with get_db() as conn:
#         # Get list of existing tables
#         existing = {
#             row[0] for row in
#             conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
#         }

#         # Add content_hash column to rfp_documents if missing (older DBs)
#         try:
#             conn.execute("ALTER TABLE rfp_documents ADD COLUMN content_hash TEXT")
#             print("[DB] Migration: added content_hash column to rfp_documents")
#         except Exception:
#             pass  # column already exists

#         # Add scorer_json column to rfp_documents if missing (older DBs)
#         try:
#             conn.execute("ALTER TABLE rfp_documents ADD COLUMN scorer_json TEXT")
#             print("[DB] Migration: added scorer_json column to rfp_documents")
#         except Exception:
#             pass  # column already exists

#         if "pricing_estimates" not in existing:
#             conn.execute("""
#                 CREATE TABLE IF NOT EXISTS pricing_estimates (
#                     estimate_id    TEXT PRIMARY KEY,
#                     rfp_id         TEXT NOT NULL,
#                     pricing_json   TEXT NOT NULL,
#                     grand_total_inr INTEGER,
#                     created_at     REAL NOT NULL,
#                     FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
#                 )
#             """)
#             print("[DB] Migration: created pricing_estimates table")
#             conn.commit()

#         if "clarification_questions" not in existing:
#             conn.execute("""
#                 CREATE TABLE IF NOT EXISTS clarification_questions (
#                     question_id      TEXT PRIMARY KEY,
#                     rfp_id           TEXT NOT NULL,
#                     field            TEXT NOT NULL,
#                     question         TEXT NOT NULL,
#                     why_important    TEXT,
#                     proposal_section TEXT,
#                     priority         TEXT NOT NULL,
#                     created_at       REAL NOT NULL,
#                     FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
#                 )
#             """)
#             print("[DB] Migration: created clarification_questions table")
#             conn.commit()

#         if "gate_decisions" not in existing:
#             conn.execute("""
#                 CREATE TABLE IF NOT EXISTS gate_decisions (
#                     decision_id  TEXT PRIMARY KEY,
#                     rfp_id       TEXT NOT NULL,
#                     gate         INTEGER NOT NULL DEFAULT 1,
#                     decision     TEXT NOT NULL,
#                     reason       TEXT,
#                     decided_at   REAL NOT NULL,
#                     FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
#                 )
#             """)
#             print("[DB] Migration: created gate_decisions table")

#         if "kb_documents" not in existing:
#             conn.execute("""
#                 CREATE TABLE IF NOT EXISTS kb_documents (
#                     doc_id       TEXT PRIMARY KEY,
#                     file_name    TEXT NOT NULL,
#                     project_name TEXT,
#                     client       TEXT,
#                     sector       TEXT,
#                     technologies TEXT,
#                     chunk_count  INTEGER NOT NULL DEFAULT 0,
#                     ingested_at  REAL NOT NULL
#                 )
#             """)
#             print("[DB] Migration: created kb_documents table")

#         conn.commit()


# def seed_default_profile() -> None:
#     """
#     Insert the default company profile if no profile exists yet.
#     If a profile already exists, merge any NEW keys from DEFAULT_COMPANY_PROFILE
#     that are missing — this handles the case where new fields (like rate_card)
#     are added to settings.py after the DB was first created.

#     Existing keys are never overwritten — manual edits are preserved.
#     """
#     with get_db() as conn:
#         row = conn.execute(
#             "SELECT profile_json FROM company_profiles WHERE profile_id = 'default'"
#         ).fetchone()

#         if not row:
#             # Fresh install — seed the full default profile
#             conn.execute(
#                 """
#                 INSERT INTO company_profiles (profile_id, profile_json, updated_at)
#                 VALUES ('default', ?, ?)
#                 """,
#                 (json.dumps(DEFAULT_COMPANY_PROFILE), time.time())
#             )
#             conn.commit()
#             print("[DB] Default company profile seeded")
#         else:
#             # Profile exists — merge any missing keys from DEFAULT_COMPANY_PROFILE
#             existing_profile = json.loads(row["profile_json"])
#             missing_keys = []

#             for key, value in DEFAULT_COMPANY_PROFILE.items():
#                 if key not in existing_profile:
#                     existing_profile[key] = value
#                     missing_keys.append(key)

#             if missing_keys:
#                 conn.execute(
#                     """
#                     UPDATE company_profiles
#                     SET profile_json = ?, updated_at = ?
#                     WHERE profile_id = 'default'
#                     """,
#                     (json.dumps(existing_profile), time.time())
#                 )
#                 conn.commit()
#                 print(f"[DB] Profile updated — merged new keys: {', '.join(missing_keys)}")
#             else:
#                 print("[DB] Company profile up to date — no new keys to merge")


# # ── RFP Documents ─────────────────────────────────────────────────────────────

# def store_raw_text(rfp_id: str, source_name: str, raw_text: str,
#                    content_hash: str = None) -> None:
#     """
#     Persist raw extracted text immediately after extraction.
#     content_hash is a SHA-256 of the raw text used for deduplication.
#     Called BEFORE any LLM calls — if the pipeline fails mid-way,
#     the source text is already safe and can be reprocessed.
#     """
#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT INTO rfp_documents
#                 (rfp_id, source_name, raw_text, content_hash, created_at)
#             VALUES (?, ?, ?, ?, ?)
#             """,
#             (rfp_id, source_name, raw_text, content_hash, time.time())
#         )
#         conn.commit()


# def fetch_rfp_by_hash(content_hash: str):
#     """
#     Look up an existing RFP by its content hash.
#     Returns the stored row if this exact document has been analysed before,
#     or None if this is a new document.
#     Used for deduplication — same file upload returns same rfp_id.
#     """
#     with get_db() as conn:
#         return conn.execute(
#             """
#             SELECT * FROM rfp_documents
#             WHERE content_hash = ? AND summary_json IS NOT NULL
#             ORDER BY created_at DESC
#             LIMIT 1
#             """,
#             (content_hash,)
#         ).fetchone()


# def store_summary(rfp_id: str, summary: dict) -> None:
#     """
#     Update the existing row with the completed summary JSON.
#     Called after all 3 LLM calls succeed and the output is validated.
#     """
#     with get_db() as conn:
#         conn.execute(
#             """
#             UPDATE rfp_documents
#             SET summary_json = ?, processed_at = ?
#             WHERE rfp_id = ?
#             """,
#             (json.dumps(summary), time.time(), rfp_id)
#         )
#         conn.commit()


# def store_scorer_input(rfp_id: str, scorer_input: dict) -> None:
#     """
#     Store the scorer_input JSON extracted by the analyser.
#     This is separate from summary_json — it contains verbatim clause
#     extractions specifically designed for the bid scorer to read.
#     Called at the same time as store_summary after Call 3 completes.
#     """
#     with get_db() as conn:
#         conn.execute(
#             """
#             UPDATE rfp_documents
#             SET scorer_json = ?
#             WHERE rfp_id = ?
#             """,
#             (json.dumps(scorer_input), rfp_id)
#         )
#         conn.commit()


# def fetch_scorer_input(rfp_id: str):
#     """
#     Retrieve scorer_input JSON for a given rfp_id.
#     Returns None if not yet extracted.
#     Called by: POST /api/score/{rfp_id}
#     """
#     with get_db() as conn:
#         row = conn.execute(
#             "SELECT scorer_json FROM rfp_documents WHERE rfp_id = ?",
#             (rfp_id,)
#         ).fetchone()
#     if row and row["scorer_json"]:
#         return json.loads(row["scorer_json"])
#     return None


# def fetch_rfp(rfp_id: str):
#     """Retrieve a full RFP record by ID. Returns None if not found."""
#     with get_db() as conn:
#         return conn.execute(
#             "SELECT * FROM rfp_documents WHERE rfp_id = ?", (rfp_id,)
#         ).fetchone()


# # ── Bid Scores ────────────────────────────────────────────────────────────────

# def store_bid_score(rfp_id: str, score_data: dict) -> str:
#     """
#     Persist scorer output to bid_scores table.
#     Returns the generated score_id.
#     """
#     score_id = str(uuid.uuid4())
#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT INTO bid_scores
#                 (score_id, rfp_id, overall_score, recommendation,
#                  confidence, score_json, scored_at)
#             VALUES (?, ?, ?, ?, ?, ?, ?)
#             """,
#             (
#                 score_id, rfp_id,
#                 score_data.get("overall_score", 0),
#                 score_data.get("recommendation", "REVIEW"),
#                 score_data.get("confidence", "LOW"),
#                 json.dumps(score_data),
#                 time.time()
#             )
#         )
#         conn.commit()
#     return score_id


# def fetch_bid_score(rfp_id: str):
#     """
#     Retrieve the most recent bid score for an rfp_id.
#     Returns None if the RFP has not been scored yet.
#     """
#     with get_db() as conn:
#         return conn.execute(
#             """
#             SELECT * FROM bid_scores
#             WHERE rfp_id = ?
#             ORDER BY scored_at DESC
#             LIMIT 1
#             """,
#             (rfp_id,)
#         ).fetchone()


# # ── Company Profile ───────────────────────────────────────────────────────────

# def get_company_profile() -> dict:
#     """
#     Retrieve the current company profile.
#     Falls back to DEFAULT_COMPANY_PROFILE if the DB row is missing.
#     """
#     with get_db() as conn:
#         row = conn.execute(
#             "SELECT profile_json FROM company_profiles WHERE profile_id = 'default'"
#         ).fetchone()
#     return json.loads(row["profile_json"]) if row else DEFAULT_COMPANY_PROFILE


# def update_company_profile(new_profile: dict) -> None:
#     """
#     Overwrite the company profile.
#     INSERT OR REPLACE handles both first insert and subsequent updates.
#     """
#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT OR REPLACE INTO company_profiles (profile_id, profile_json, updated_at)
#             VALUES ('default', ?, ?)
#             """,
#             (json.dumps(new_profile), time.time())
#         )
#         conn.commit()


# # ── Gate Decisions ────────────────────────────────────────────────────────────

# def store_gate_decision(rfp_id: str, gate: int, decision: str,
#                         reason: str = None) -> str:
#     """
#     Record a human gate decision.

#     Args:
#       rfp_id:   the RFP being decided on
#       gate:     which gate (1 = bid/no-bid, future: 2, 3, 4, 5)
#       decision: "BID" or "NO_BID"
#       reason:   optional free-text note the human typed

#     Returns the generated decision_id.

#     Called by: POST /api/decision/{rfp_id}
#     """
#     decision_id = str(uuid.uuid4())
#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT INTO gate_decisions
#                 (decision_id, rfp_id, gate, decision, reason, decided_at)
#             VALUES (?, ?, ?, ?, ?, ?)
#             """,
#             (decision_id, rfp_id, gate, decision.upper(), reason, time.time())
#         )
#         conn.commit()
#     return decision_id


# def fetch_gate_decision(rfp_id: str, gate: int = 1):
#     """
#     Retrieve the most recent human decision for an rfp_id + gate.
#     Returns None if no decision has been recorded yet.

#     Called by: GET /api/decision/{rfp_id}
#     """
#     with get_db() as conn:
#         return conn.execute(
#             """
#             SELECT * FROM gate_decisions
#             WHERE rfp_id = ? AND gate = ?
#             ORDER BY decided_at DESC
#             LIMIT 1
#             """,
#             (rfp_id, gate)
#         ).fetchone()


# # ── KB Documents ──────────────────────────────────────────────────────────────

# def store_kb_document(file_name: str, project_name: str = None,
#                       client: str = None, sector: str = None,
#                       technologies: str = None, chunk_count: int = 0) -> str:
#     """
#     Record a document that has been ingested into the FAISS knowledge base.
#     Returns the generated doc_id.

#     Called by: POST /api/kb/ingest after embeddings are stored in FAISS.
#     """
#     doc_id = str(uuid.uuid4())
#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT INTO kb_documents
#                 (doc_id, file_name, project_name, client,
#                  sector, technologies, chunk_count, ingested_at)
#             VALUES (?, ?, ?, ?, ?, ?, ?, ?)
#             """,
#             (doc_id, file_name, project_name, client,
#              sector, technologies, chunk_count, time.time())
#         )
#         conn.commit()
#     return doc_id


# def fetch_kb_documents() -> list:
#     """
#     Return all documents currently in the knowledge base.
#     Used by GET /api/kb/documents to show what's searchable.
#     """
#     with get_db() as conn:
#         rows = conn.execute(
#             "SELECT * FROM kb_documents ORDER BY ingested_at DESC"
#         ).fetchall()
#     return [dict(row) for row in rows]


# def delete_kb_document(doc_id: str) -> bool:
#     """
#     Remove a document record from the DB.
#     Note: also call kb_store.remove_doc(doc_id) to remove its vectors from FAISS.
#     Returns True if a row was deleted, False if doc_id was not found.
#     """
#     with get_db() as conn:
#         cursor = conn.execute(
#             "DELETE FROM kb_documents WHERE doc_id = ?", (doc_id,)
#         )
#         conn.commit()
#     return cursor.rowcount > 0


# def kb_document_exists(file_name: str) -> bool:
#     """
#     Check if a file has already been ingested by its filename.
#     Used to prevent duplicate ingestion of the same document.
#     """
#     with get_db() as conn:
#         row = conn.execute(
#             "SELECT 1 FROM kb_documents WHERE file_name = ?", (file_name,)
#         ).fetchone()
#     return row is not None


# # ── Clarification Questions ───────────────────────────────────────────────────

# def store_clarification_questions(rfp_id: str, questions: list) -> int:
#     """
#     Store a list of clarification questions for an RFP.
#     Deletes any existing questions for this rfp_id before inserting
#     so re-running the generator always produces a fresh clean set.
#     Returns the number of questions stored.
#     """
#     with get_db() as conn:
#         conn.execute(
#             "DELETE FROM clarification_questions WHERE rfp_id = ?", (rfp_id,)
#         )
#         for q in questions:
#             conn.execute(
#                 """
#                 INSERT INTO clarification_questions
#                     (question_id, rfp_id, field, question,
#                      why_important, proposal_section, priority, created_at)
#                 VALUES (?, ?, ?, ?, ?, ?, ?, ?)
#                 """,
#                 (
#                     str(uuid.uuid4()), rfp_id,
#                     q.get("field", ""),
#                     q.get("question", ""),
#                     q.get("why_important", ""),
#                     q.get("proposal_section", ""),
#                     q.get("priority", "MEDIUM"),
#                     time.time()
#                 )
#             )
#         conn.commit()
#     return len(questions)


# def fetch_clarification_questions(rfp_id: str) -> list:
#     """
#     Retrieve all clarification questions for an RFP.
#     Returns empty list if none generated yet.
#     """
#     with get_db() as conn:
#         rows = conn.execute(
#             """
#             SELECT * FROM clarification_questions
#             WHERE rfp_id = ?
#             ORDER BY
#                 CASE priority
#                     WHEN 'HIGH'   THEN 1
#                     WHEN 'MEDIUM' THEN 2
#                     WHEN 'LOW'    THEN 3
#                     ELSE 4
#                 END,
#                 created_at
#             """,
#             (rfp_id,)
#         ).fetchall()
#     return [dict(row) for row in rows]


# # ── Pricing Estimates ─────────────────────────────────────────────────────────

# def store_pricing_estimate(rfp_id: str, pricing_data: dict) -> str:
#     """
#     Store a pricing estimate for an RFP.
#     Returns the generated estimate_id.
#     Called by: POST /api/price/{rfp_id}
#     """
#     estimate_id     = str(uuid.uuid4())
#     grand_total_inr = pricing_data.get("summary", {}).get("grand_total_inr", 0)

#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT INTO pricing_estimates
#                 (estimate_id, rfp_id, pricing_json, grand_total_inr, created_at)
#             VALUES (?, ?, ?, ?, ?)
#             """,
#             (estimate_id, rfp_id, json.dumps(pricing_data),
#              grand_total_inr, time.time())
#         )
#         conn.commit()
#     return estimate_id


# def fetch_pricing_estimate(rfp_id: str):
#     """
#     Fetch the most recent pricing estimate for an RFP.
#     Returns None if not yet estimated.
#     Called by: GET /api/price/{rfp_id}
#     """
#     with get_db() as conn:
#         row = conn.execute(
#             """
#             SELECT * FROM pricing_estimates
#             WHERE rfp_id = ?
#             ORDER BY created_at DESC
#             LIMIT 1
#             """,
#             (rfp_id,)
#         ).fetchone()
#     if row:
#         result = dict(row)
#         result["pricing_data"] = json.loads(result["pricing_json"])
#         return result
#     return None


"""
database/db.py
==============
All database operations for the RFP automation system.

Tables:
  rfp_documents    — raw text + summary for every uploaded RFP
  bid_scores       — scorer output for every rfp_id that has been scored
  company_profiles — single-row config table for the vendor's profile
  gate_decisions   — human Gate 1 bid/no-bid decisions with reason and timestamp
  kb_documents               — metadata for every document ingested into the knowledge base
  clarification_questions    — gap-based questions generated for each RFP
  pricing_estimates          — pricing table output from the Pricing Estimator agent
  kb_approvals               — human-approved KB reference list per rfp_id
  pricing_approvals          — human-approved pricing per rfp_id

Design decisions:
  - SQLite for POC: zero setup, zero cost, file-based, works on any machine.
  - check_same_thread=False: required because FastAPI runs handlers in a
    thread pool separate from the main thread.
  - row_factory=sqlite3.Row: makes query results behave like dicts so you
    can write row["rfp_id"] instead of row[0].
  - Every function opens and closes its own connection via get_db().
    This avoids connection state issues across async requests.
"""

import json
import sqlite3
import time
import uuid
from contextlib import contextmanager

from config.settings import DB_PATH, DEFAULT_COMPANY_PROFILE


# ── Connection manager ────────────────────────────────────────────────────────

@contextmanager
def get_db():
    """
    Context manager for SQLite connections.
    Always closes the connection — even if an exception is raised inside
    the with block. Use like:

        with get_db() as conn:
            conn.execute(...)
            conn.commit()
    """
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


# ── Initialisation ────────────────────────────────────────────────────────────

def init_db() -> None:
    """
    Create all tables if they don't exist. Safe to call on every restart
    because of IF NOT EXISTS — existing data is never touched.
    """
    with get_db() as conn:

        # Table 1 — RFP documents
        # Stores the raw extracted text and structured summary for every RFP.
        # raw_text is stored BEFORE any LLM calls (crash-safe).
        # summary_json is added AFTER the 3-call pipeline completes.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS rfp_documents (
                rfp_id       TEXT PRIMARY KEY,
                source_name  TEXT NOT NULL,
                raw_text     TEXT NOT NULL,
                summary_json TEXT,
                scorer_json  TEXT,
                content_hash TEXT,
                created_at   REAL NOT NULL,
                processed_at REAL
            )
        """)

        # Table 2 — Bid scores
        # One row per scoring call. Top-level fields duplicated as real
        # columns for easy filtering without JSON parsing.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS bid_scores (
                score_id       TEXT PRIMARY KEY,
                rfp_id         TEXT NOT NULL,
                overall_score  INTEGER NOT NULL,
                recommendation TEXT NOT NULL,
                confidence     TEXT NOT NULL,
                score_json     TEXT NOT NULL,
                scored_at      REAL NOT NULL,
                FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
            )
        """)

        # Table 3 — Company profile
        # Single-row table. profile_id is always "default".
        # Use INSERT OR REPLACE to update — never INSERT a second row.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS company_profiles (
                profile_id   TEXT PRIMARY KEY,
                profile_json TEXT NOT NULL,
                updated_at   REAL NOT NULL
            )
        """)

        # Table 4 — Gate decisions
        # Records the human's Gate 1 decision for every scored RFP.
        # decision: BID | NO_BID
        # reason:   optional free-text note from the human
        # decided_at: unix timestamp of when the button was clicked
        conn.execute("""
            CREATE TABLE IF NOT EXISTS gate_decisions (
                decision_id  TEXT PRIMARY KEY,
                rfp_id       TEXT NOT NULL,
                gate         INTEGER NOT NULL DEFAULT 1,
                decision     TEXT NOT NULL,
                reason       TEXT,
                decided_at   REAL NOT NULL,
                FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
            )
        """)

        # Table 5 — KB Documents
        # Tracks every document ingested into the FAISS knowledge base.
        # The actual vectors live in the FAISS index on disk.
        # This table stores the metadata so we can display what's in the KB,
        # filter searches by sector, and avoid re-ingesting the same file.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS kb_documents (
                doc_id       TEXT PRIMARY KEY,
                file_name    TEXT NOT NULL,
                project_name TEXT,
                client       TEXT,
                sector       TEXT,
                technologies TEXT,
                chunk_count  INTEGER NOT NULL DEFAULT 0,
                ingested_at  REAL NOT NULL
            )
        """)

        # Table 6 — Clarification Questions
        # Stores gap-detected questions for each RFP.
        # Generated by scanning summary JSON for missing/empty fields.
        # Each question maps to a proposal section for Phase 3.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS clarification_questions (
                question_id      TEXT PRIMARY KEY,
                rfp_id           TEXT NOT NULL,
                field            TEXT NOT NULL,
                question         TEXT NOT NULL,
                why_important    TEXT,
                proposal_section TEXT,
                priority         TEXT NOT NULL,
                created_at       REAL NOT NULL,
                FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
            )
        """)

        # Table 7 — Pricing Estimates
        # Stores the output of the Pricing Estimator agent.
        # One row per pricing run per rfp_id.
        # Most recent row is the active estimate.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS pricing_estimates (
                estimate_id    TEXT PRIMARY KEY,
                rfp_id         TEXT NOT NULL,
                pricing_json   TEXT NOT NULL,
                grand_total_inr INTEGER,
                created_at     REAL NOT NULL,
                FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
            )
        """)

        # Table 8 — KB Approvals
        # Stores the human-approved list of KB references after Gate 2.
        # approved_refs_json: list of approved match dicts with optional notes.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS kb_approvals (
                approval_id       TEXT PRIMARY KEY,
                rfp_id            TEXT NOT NULL UNIQUE,
                approved_refs_json TEXT NOT NULL,
                approved_at       REAL NOT NULL,
                FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
            )
        """)

        # Table 9 — Pricing Approvals
        # Stores the human-approved pricing after Gate 3.
        # approved_pricing_json: final pricing dict with any human adjustments.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS pricing_approvals (
                approval_id          TEXT PRIMARY KEY,
                rfp_id               TEXT NOT NULL UNIQUE,
                approved_pricing_json TEXT NOT NULL,
                grand_total_inr      INTEGER,
                approved_at          REAL NOT NULL,
                FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
            )
        """)

        # Table 10 — Proposal Drafts
        # Stores the generated proposal with all 6 sections.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS proposal_drafts (
                draft_id     TEXT PRIMARY KEY,
                rfp_id       TEXT NOT NULL,
                draft_json   TEXT NOT NULL,
                created_at   REAL NOT NULL,
                FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
            )
        """)

        conn.commit()


def migrate_db() -> None:
    """
    Run after init_db() on every startup.
    Checks for tables that may be missing from an older DB file
    and creates them without touching existing data.

    This handles the case where the server was running with an older
    version of db.py that did not have gate_decisions or kb_documents.
    CREATE TABLE IF NOT EXISTS is idempotent — safe to call every time.
    """
    with get_db() as conn:
        # Get list of existing tables
        existing = {
            row[0] for row in
            conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }

        # Add content_hash column to rfp_documents if missing (older DBs)
        try:
            conn.execute("ALTER TABLE rfp_documents ADD COLUMN content_hash TEXT")
            print("[DB] Migration: added content_hash column to rfp_documents")
        except Exception:
            pass  # column already exists

        # Add scorer_json column to rfp_documents if missing (older DBs)
        try:
            conn.execute("ALTER TABLE rfp_documents ADD COLUMN scorer_json TEXT")
            print("[DB] Migration: added scorer_json column to rfp_documents")
        except Exception:
            pass  # column already exists

        if "proposal_drafts" not in existing:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS proposal_drafts (
                    draft_id   TEXT PRIMARY KEY,
                    rfp_id     TEXT NOT NULL,
                    draft_json TEXT NOT NULL,
                    created_at REAL NOT NULL
                )
            """)
            print("[DB] Migration: created proposal_drafts table")
            conn.commit()

        if "kb_approvals" not in existing:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS kb_approvals (
                    approval_id        TEXT PRIMARY KEY,
                    rfp_id             TEXT NOT NULL UNIQUE,
                    approved_refs_json TEXT NOT NULL,
                    approved_at        REAL NOT NULL
                )
            """)
            print("[DB] Migration: created kb_approvals table")
            conn.commit()

        if "pricing_approvals" not in existing:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS pricing_approvals (
                    approval_id           TEXT PRIMARY KEY,
                    rfp_id                TEXT NOT NULL UNIQUE,
                    approved_pricing_json TEXT NOT NULL,
                    grand_total_inr       INTEGER,
                    approved_at           REAL NOT NULL
                )
            """)
            print("[DB] Migration: created pricing_approvals table")
            conn.commit()

        if "pricing_estimates" not in existing:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS pricing_estimates (
                    estimate_id    TEXT PRIMARY KEY,
                    rfp_id         TEXT NOT NULL,
                    pricing_json   TEXT NOT NULL,
                    grand_total_inr INTEGER,
                    created_at     REAL NOT NULL,
                    FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
                )
            """)
            print("[DB] Migration: created pricing_estimates table")
            conn.commit()

        if "clarification_questions" not in existing:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS clarification_questions (
                    question_id      TEXT PRIMARY KEY,
                    rfp_id           TEXT NOT NULL,
                    field            TEXT NOT NULL,
                    question         TEXT NOT NULL,
                    why_important    TEXT,
                    proposal_section TEXT,
                    priority         TEXT NOT NULL,
                    created_at       REAL NOT NULL,
                    FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
                )
            """)
            print("[DB] Migration: created clarification_questions table")
            conn.commit()

        if "gate_decisions" not in existing:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS gate_decisions (
                    decision_id  TEXT PRIMARY KEY,
                    rfp_id       TEXT NOT NULL,
                    gate         INTEGER NOT NULL DEFAULT 1,
                    decision     TEXT NOT NULL,
                    reason       TEXT,
                    decided_at   REAL NOT NULL,
                    FOREIGN KEY (rfp_id) REFERENCES rfp_documents(rfp_id)
                )
            """)
            print("[DB] Migration: created gate_decisions table")

        if "kb_documents" not in existing:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS kb_documents (
                    doc_id       TEXT PRIMARY KEY,
                    file_name    TEXT NOT NULL,
                    project_name TEXT,
                    client       TEXT,
                    sector       TEXT,
                    technologies TEXT,
                    chunk_count  INTEGER NOT NULL DEFAULT 0,
                    ingested_at  REAL NOT NULL
                )
            """)
            print("[DB] Migration: created kb_documents table")

        conn.commit()


def seed_default_profile() -> None:
    """
    Insert the default company profile if no profile exists yet.
    If a profile already exists, merge any NEW keys from DEFAULT_COMPANY_PROFILE
    that are missing — this handles the case where new fields (like rate_card)
    are added to settings.py after the DB was first created.

    Existing keys are never overwritten — manual edits are preserved.
    """
    with get_db() as conn:
        row = conn.execute(
            "SELECT profile_json FROM company_profiles WHERE profile_id = 'default'"
        ).fetchone()

        if not row:
            # Fresh install — seed the full default profile
            conn.execute(
                """
                INSERT INTO company_profiles (profile_id, profile_json, updated_at)
                VALUES ('default', ?, ?)
                """,
                (json.dumps(DEFAULT_COMPANY_PROFILE), time.time())
            )
            conn.commit()
            print("[DB] Default company profile seeded")
        else:
            # Profile exists — merge any missing keys from DEFAULT_COMPANY_PROFILE
            existing_profile = json.loads(row["profile_json"])
            missing_keys = []

            for key, value in DEFAULT_COMPANY_PROFILE.items():
                if key not in existing_profile:
                    existing_profile[key] = value
                    missing_keys.append(key)

            if missing_keys:
                conn.execute(
                    """
                    UPDATE company_profiles
                    SET profile_json = ?, updated_at = ?
                    WHERE profile_id = 'default'
                    """,
                    (json.dumps(existing_profile), time.time())
                )
                conn.commit()
                print(f"[DB] Profile updated — merged new keys: {', '.join(missing_keys)}")
            else:
                print("[DB] Company profile up to date — no new keys to merge")


# ── RFP Documents ─────────────────────────────────────────────────────────────

def store_raw_text(rfp_id: str, source_name: str, raw_text: str,
                   content_hash: str = None) -> None:
    """
    Persist raw extracted text immediately after extraction.
    content_hash is a SHA-256 of the raw text used for deduplication.
    Called BEFORE any LLM calls — if the pipeline fails mid-way,
    the source text is already safe and can be reprocessed.
    """
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO rfp_documents
                (rfp_id, source_name, raw_text, content_hash, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (rfp_id, source_name, raw_text, content_hash, time.time())
        )
        conn.commit()


def fetch_rfp_by_hash(content_hash: str):
    """
    Look up an existing RFP by its content hash.
    Returns the stored row if this exact document has been analysed before,
    or None if this is a new document.
    Used for deduplication — same file upload returns same rfp_id.
    """
    with get_db() as conn:
        return conn.execute(
            """
            SELECT * FROM rfp_documents
            WHERE content_hash = ? AND summary_json IS NOT NULL
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (content_hash,)
        ).fetchone()


def store_summary(rfp_id: str, summary: dict) -> None:
    """
    Update the existing row with the completed summary JSON.
    Called after all 3 LLM calls succeed and the output is validated.
    """
    with get_db() as conn:
        conn.execute(
            """
            UPDATE rfp_documents
            SET summary_json = ?, processed_at = ?
            WHERE rfp_id = ?
            """,
            (json.dumps(summary), time.time(), rfp_id)
        )
        conn.commit()


def store_scorer_input(rfp_id: str, scorer_input: dict) -> None:
    """
    Store the scorer_input JSON extracted by the analyser.
    This is separate from summary_json — it contains verbatim clause
    extractions specifically designed for the bid scorer to read.
    Called at the same time as store_summary after Call 3 completes.
    """
    with get_db() as conn:
        conn.execute(
            """
            UPDATE rfp_documents
            SET scorer_json = ?
            WHERE rfp_id = ?
            """,
            (json.dumps(scorer_input), rfp_id)
        )
        conn.commit()


def fetch_scorer_input(rfp_id: str):
    """
    Retrieve scorer_input JSON for a given rfp_id.
    Returns None if not yet extracted.
    Called by: POST /api/score/{rfp_id}
    """
    with get_db() as conn:
        row = conn.execute(
            "SELECT scorer_json FROM rfp_documents WHERE rfp_id = ?",
            (rfp_id,)
        ).fetchone()
    if row and row["scorer_json"]:
        return json.loads(row["scorer_json"])
    return None


def fetch_rfp(rfp_id: str):
    """Retrieve a full RFP record by ID. Returns None if not found."""
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM rfp_documents WHERE rfp_id = ?", (rfp_id,)
        ).fetchone()


# ── Bid Scores ────────────────────────────────────────────────────────────────

def store_bid_score(rfp_id: str, score_data: dict) -> str:
    """
    Persist scorer output to bid_scores table.
    Returns the generated score_id.
    """
    score_id = str(uuid.uuid4())
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO bid_scores
                (score_id, rfp_id, overall_score, recommendation,
                 confidence, score_json, scored_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                score_id, rfp_id,
                score_data.get("overall_score", 0),
                score_data.get("recommendation", "REVIEW"),
                score_data.get("confidence", "LOW"),
                json.dumps(score_data),
                time.time()
            )
        )
        conn.commit()
    return score_id


def fetch_bid_score(rfp_id: str):
    """
    Retrieve the most recent bid score for an rfp_id.
    Returns None if the RFP has not been scored yet.
    """
    with get_db() as conn:
        return conn.execute(
            """
            SELECT * FROM bid_scores
            WHERE rfp_id = ?
            ORDER BY scored_at DESC
            LIMIT 1
            """,
            (rfp_id,)
        ).fetchone()


# ── Company Profile ───────────────────────────────────────────────────────────

def get_company_profile() -> dict:
    """
    Retrieve the current company profile.
    Falls back to DEFAULT_COMPANY_PROFILE if the DB row is missing.
    """
    with get_db() as conn:
        row = conn.execute(
            "SELECT profile_json FROM company_profiles WHERE profile_id = 'default'"
        ).fetchone()
    return json.loads(row["profile_json"]) if row else DEFAULT_COMPANY_PROFILE


def update_company_profile(new_profile: dict) -> None:
    """
    Overwrite the company profile.
    INSERT OR REPLACE handles both first insert and subsequent updates.
    """
    with get_db() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO company_profiles (profile_id, profile_json, updated_at)
            VALUES ('default', ?, ?)
            """,
            (json.dumps(new_profile), time.time())
        )
        conn.commit()


# ── Gate Decisions ────────────────────────────────────────────────────────────

def store_gate_decision(rfp_id: str, gate: int, decision: str,
                        reason: str = None) -> str:
    """
    Record a human gate decision.

    Args:
      rfp_id:   the RFP being decided on
      gate:     which gate (1 = bid/no-bid, future: 2, 3, 4, 5)
      decision: "BID" or "NO_BID"
      reason:   optional free-text note the human typed

    Returns the generated decision_id.

    Called by: POST /api/decision/{rfp_id}
    """
    decision_id = str(uuid.uuid4())
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO gate_decisions
                (decision_id, rfp_id, gate, decision, reason, decided_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (decision_id, rfp_id, gate, decision.upper(), reason, time.time())
        )
        conn.commit()
    return decision_id


def fetch_gate_decision(rfp_id: str, gate: int = 1):
    """
    Retrieve the most recent human decision for an rfp_id + gate.
    Returns None if no decision has been recorded yet.

    Called by: GET /api/decision/{rfp_id}
    """
    with get_db() as conn:
        return conn.execute(
            """
            SELECT * FROM gate_decisions
            WHERE rfp_id = ? AND gate = ?
            ORDER BY decided_at DESC
            LIMIT 1
            """,
            (rfp_id, gate)
        ).fetchone()


# ── KB Documents ──────────────────────────────────────────────────────────────

# def store_kb_document(file_name: str, project_name: str = None,
#                       client: str = None, sector: str = None,
#                       technologies: str = None, chunk_count: int = 0) -> str:
#     """
#     Record a document that has been ingested into the FAISS knowledge base.
#     Returns the generated doc_id.

#     Called by: POST /api/kb/ingest after embeddings are stored in FAISS.
#     """
#     doc_id = str(uuid.uuid4())
#     with get_db() as conn:
#         conn.execute(
#             """
#             INSERT INTO kb_documents
#                 (doc_id, file_name, project_name, client,
#                  sector, technologies, chunk_count, ingested_at)
#             VALUES (?, ?, ?, ?, ?, ?, ?, ?)
#             """,
#             (doc_id, file_name, project_name, client,
#              sector, technologies, chunk_count, time.time())
#         )
#         conn.commit()
#     return doc_id


# ── REPLACE the existing store_kb_document() in database/db.py with this ──────
#
# The only change: accept an explicit doc_id parameter instead of generating
# a new UUID internally. This ensures the FAISS metadata and the SQLite row
# share the same identifier, which is required for remove_doc() to work and
# for KB matcher results to be correctly attributable to ingested documents.

def store_kb_document(
    file_name:    str,
    doc_id:       str,          # ← NEW: pass the UUID generated in ingest.py
    project_name: str = None,
    client:       str = None,
    sector:       str = None,
    technologies: str = None,
    chunk_count:  int = 0,
) -> str:
    """
    Record a document that has been ingested into the FAISS knowledge base.
    Returns the doc_id that was stored (same value that was passed in).

    IMPORTANT: doc_id must be the same UUID that was embedded into the FAISS
    chunk metadata — see ingest.py. Using a freshly generated UUID here (as
    the old code did) breaks remove_doc() and makes FAISS chunks untraceable.

    Called by: vector_store/ingest.py after embeddings are stored in FAISS.
    """
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO kb_documents
                (doc_id, file_name, project_name, client,
                 sector, technologies, chunk_count, ingested_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (doc_id, file_name, project_name, client,
             sector, technologies, chunk_count, time.time())
        )
        conn.commit()
    return doc_id   # return same ID, not a new one


def fetch_kb_documents() -> list:
    """
    Return all documents currently in the knowledge base.
    Used by GET /api/kb/documents to show what's searchable.
    """
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM kb_documents ORDER BY ingested_at DESC"
        ).fetchall()
    return [dict(row) for row in rows]


def delete_kb_document(doc_id: str) -> bool:
    """
    Remove a document record from the DB.
    Note: also call kb_store.remove_doc(doc_id) to remove its vectors from FAISS.
    Returns True if a row was deleted, False if doc_id was not found.
    """
    with get_db() as conn:
        cursor = conn.execute(
            "DELETE FROM kb_documents WHERE doc_id = ?", (doc_id,)
        )
        conn.commit()
    return cursor.rowcount > 0


def kb_document_exists(file_name: str) -> bool:
    """
    Check if a file has already been ingested by its filename.
    Used to prevent duplicate ingestion of the same document.
    """
    with get_db() as conn:
        row = conn.execute(
            "SELECT 1 FROM kb_documents WHERE file_name = ?", (file_name,)
        ).fetchone()
    return row is not None


# ── Clarification Questions ───────────────────────────────────────────────────

def store_clarification_questions(rfp_id: str, questions: list) -> int:
    """
    Store a list of clarification questions for an RFP.
    Deletes any existing questions for this rfp_id before inserting
    so re-running the generator always produces a fresh clean set.
    Returns the number of questions stored.
    """
    with get_db() as conn:
        conn.execute(
            "DELETE FROM clarification_questions WHERE rfp_id = ?", (rfp_id,)
        )
        for q in questions:
            conn.execute(
                """
                INSERT INTO clarification_questions
                    (question_id, rfp_id, field, question,
                     why_important, proposal_section, priority, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()), rfp_id,
                    q.get("field", ""),
                    q.get("question", ""),
                    q.get("why_important", ""),
                    q.get("proposal_section", ""),
                    q.get("priority", "MEDIUM"),
                    time.time()
                )
            )
        conn.commit()
    return len(questions)


def fetch_clarification_questions(rfp_id: str) -> list:
    """
    Retrieve all clarification questions for an RFP.
    Returns empty list if none generated yet.
    """
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT * FROM clarification_questions
            WHERE rfp_id = ?
            ORDER BY
                CASE priority
                    WHEN 'HIGH'   THEN 1
                    WHEN 'MEDIUM' THEN 2
                    WHEN 'LOW'    THEN 3
                    ELSE 4
                END,
                created_at
            """,
            (rfp_id,)
        ).fetchall()
    return [dict(row) for row in rows]


# ── Pricing Estimates ─────────────────────────────────────────────────────────

def store_pricing_estimate(rfp_id: str, pricing_data: dict) -> str:
    """
    Store a pricing estimate for an RFP.
    Returns the generated estimate_id.
    Called by: POST /api/price/{rfp_id}
    """
    estimate_id     = str(uuid.uuid4())
    grand_total_inr = pricing_data.get("summary", {}).get("grand_total_inr", 0)

    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO pricing_estimates
                (estimate_id, rfp_id, pricing_json, grand_total_inr, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (estimate_id, rfp_id, json.dumps(pricing_data),
             grand_total_inr, time.time())
        )
        conn.commit()
    return estimate_id


def fetch_pricing_estimate(rfp_id: str):
    """
    Fetch the most recent pricing estimate for an RFP.
    Returns None if not yet estimated.
    Called by: GET /api/price/{rfp_id}
    """
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT * FROM pricing_estimates
            WHERE rfp_id = ?
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (rfp_id,)
        ).fetchone()
    if row:
        result = dict(row)
        result["pricing_data"] = json.loads(result["pricing_json"])
        return result
    return None


# ── KB Approvals ──────────────────────────────────────────────────────────────

def store_kb_approval(rfp_id: str, approved_refs: list) -> str:
    """
    Store human-approved KB references after Gate 2.
    Uses INSERT OR REPLACE so re-approval overwrites previous.
    Returns approval_id.
    """
    approval_id = str(uuid.uuid4())
    with get_db() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO kb_approvals
                (approval_id, rfp_id, approved_refs_json, approved_at)
            VALUES (?, ?, ?, ?)
            """,
            (approval_id, rfp_id, json.dumps(approved_refs), time.time())
        )
        conn.commit()
    return approval_id


def fetch_kb_approval(rfp_id: str):
    """
    Fetch approved KB references for an RFP.
    Returns None if not yet approved — Gate 2 not passed.
    """
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM kb_approvals WHERE rfp_id = ?", (rfp_id,)
        ).fetchone()
    if row:
        result = dict(row)
        result["approved_refs"] = json.loads(result["approved_refs_json"])
        return result
    return None


# ── Pricing Approvals ─────────────────────────────────────────────────────────

def store_pricing_approval(rfp_id: str, approved_pricing: dict) -> str:
    """
    Store human-approved pricing after Gate 3.
    Uses INSERT OR REPLACE so re-approval overwrites previous.
    Returns approval_id.
    """
    approval_id     = str(uuid.uuid4())
    grand_total_inr = approved_pricing.get("summary", {}).get("grand_total_inr", 0)
    with get_db() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO pricing_approvals
                (approval_id, rfp_id, approved_pricing_json,
                 grand_total_inr, approved_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (approval_id, rfp_id, json.dumps(approved_pricing),
             grand_total_inr, time.time())
        )
        conn.commit()
    return approval_id


def fetch_pricing_approval(rfp_id: str):
    """
    Fetch approved pricing for an RFP.
    Returns None if not yet approved — Gate 3 not passed.
    """
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM pricing_approvals WHERE rfp_id = ?", (rfp_id,)
        ).fetchone()
    if row:
        result = dict(row)
        result["approved_pricing"] = json.loads(result["approved_pricing_json"])
        return result
    return None


# ── Proposal Drafts ───────────────────────────────────────────────────────────

def store_proposal_draft(rfp_id: str, draft_data: dict) -> str:
    """
    Store a generated proposal draft.
    Uses INSERT OR REPLACE so regeneration overwrites previous draft.
    Returns the draft_id.
    """
    draft_id = str(uuid.uuid4())
    with get_db() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO proposal_drafts
                (draft_id, rfp_id, draft_json, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (draft_id, rfp_id, json.dumps(draft_data), time.time())
        )
        conn.commit()
    return draft_id


def fetch_proposal_draft(rfp_id: str):
    """
    Fetch the most recent proposal draft for an RFP.
    Returns None if not yet generated.
    """
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT * FROM proposal_drafts
            WHERE rfp_id = ?
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (rfp_id,)
        ).fetchone()
    if row:
        result = dict(row)
        result["draft"] = json.loads(result["draft_json"])
        return result
    return None