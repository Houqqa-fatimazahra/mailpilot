"""Persistance SQLite : sessions, messages (mémoire), brouillons versionnés, audit, retours."""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone

from .config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY, created_at TEXT, current_prospect TEXT, current_draft_id TEXT
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, role TEXT, content TEXT,
    intent TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS drafts (
    id TEXT PRIMARY KEY, session_id TEXT, prospect TEXT, subject TEXT, body TEXT,
    status TEXT, version INTEGER, quality TEXT, sources TEXT, product TEXT,
    created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS draft_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT, draft_id TEXT, version INTEGER, subject TEXT,
    body TEXT, action TEXT, actor TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, draft_id TEXT, kind TEXT,
    message TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, intent TEXT, latency_ms INTEGER,
    quality_score INTEGER, regenerated INTEGER, error TEXT, created_at TEXT
);
"""

_lock = threading.Lock()


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def conn():
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(settings.db_path, check_same_thread=False)
    c.row_factory = sqlite3.Row
    try:
        with _lock:
            yield c
            c.commit()
    finally:
        c.close()


def init_db():
    with conn() as c:
        c.executescript(SCHEMA)


# ---------- sessions & mémoire ----------
def get_or_create_session(session_id: str | None) -> str:
    with conn() as c:
        if session_id and c.execute("SELECT 1 FROM sessions WHERE id=?", (session_id,)).fetchone():
            return session_id
        sid = session_id or uuid.uuid4().hex
        c.execute("INSERT INTO sessions(id, created_at) VALUES (?,?)", (sid, now()))
        return sid


def add_message(session_id: str, role: str, content: str, intent: str | None = None):
    with conn() as c:
        c.execute("INSERT INTO messages(session_id, role, content, intent, created_at) VALUES (?,?,?,?,?)",
                  (session_id, role, content, intent, now()))


def recent_messages(session_id: str, n: int) -> list[dict]:
    with conn() as c:
        rows = c.execute("SELECT role, content, intent FROM messages WHERE session_id=? ORDER BY id DESC LIMIT ?",
                         (session_id, n)).fetchall()
    return [dict(r) for r in reversed(rows)]


def set_session_state(session_id: str, prospect: dict | None = None, draft_id: str | None = None):
    with conn() as c:
        if prospect is not None:
            c.execute("UPDATE sessions SET current_prospect=? WHERE id=?", (json.dumps(prospect, ensure_ascii=False), session_id))
        if draft_id is not None:
            c.execute("UPDATE sessions SET current_draft_id=? WHERE id=?", (draft_id, session_id))


def get_session_state(session_id: str) -> dict:
    with conn() as c:
        r = c.execute("SELECT current_prospect, current_draft_id FROM sessions WHERE id=?", (session_id,)).fetchone()
    if not r:
        return {"prospect": None, "draft_id": None}
    return {"prospect": json.loads(r["current_prospect"]) if r["current_prospect"] else None,
            "draft_id": r["current_draft_id"]}


# ---------- brouillons ----------
def _row_to_draft(r) -> dict:
    d = dict(r)
    d["prospect"] = json.loads(d["prospect"] or "{}")
    d["quality"] = json.loads(d["quality"] or "{}")
    d["sources"] = json.loads(d["sources"] or "[]")
    return d


def create_draft(session_id, prospect, subject, body, quality, sources, product) -> dict:
    did = uuid.uuid4().hex[:12]
    with conn() as c:
        c.execute("""INSERT INTO drafts VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (did, session_id, json.dumps(prospect, ensure_ascii=False), subject, body, "pending_review", 1,
                   json.dumps(quality, ensure_ascii=False), json.dumps(sources, ensure_ascii=False), product, now(), now()))
        c.execute("INSERT INTO draft_history(draft_id, version, subject, body, action, actor, created_at) VALUES (?,?,?,?,?,?,?)",
                  (did, 1, subject, body, "generated", "agent", now()))
    return get_draft(did)


def get_draft(draft_id: str) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM drafts WHERE id=?", (draft_id,)).fetchone()
    return _row_to_draft(r) if r else None


def list_drafts(status: str | None = None, limit: int = 50) -> list[dict]:
    with conn() as c:
        if status:
            rows = c.execute("SELECT * FROM drafts WHERE status=? ORDER BY updated_at DESC LIMIT ?", (status, limit)).fetchall()
        else:
            rows = c.execute("SELECT * FROM drafts ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()
    return [_row_to_draft(r) for r in rows]


def update_draft(draft_id, *, subject=None, body=None, status=None, quality=None, action="edited", actor="user") -> dict:
    d = get_draft(draft_id)
    if not d:
        raise KeyError(draft_id)
    content_changed = (subject is not None and subject != d["subject"]) or (body is not None and body != d["body"])
    version = d["version"] + (1 if content_changed else 0)
    with conn() as c:
        c.execute("""UPDATE drafts SET subject=?, body=?, status=?, version=?, quality=?, updated_at=? WHERE id=?""",
                  (subject if subject is not None else d["subject"], body if body is not None else d["body"],
                   status or d["status"], version, json.dumps(quality if quality is not None else d["quality"], ensure_ascii=False),
                   now(), draft_id))
        c.execute("INSERT INTO draft_history(draft_id, version, subject, body, action, actor, created_at) VALUES (?,?,?,?,?,?,?)",
                  (draft_id, version, subject or d["subject"], body or d["body"], action, actor, now()))
    return get_draft(draft_id)


def set_draft_email(draft_id: str, email: str) -> dict:
    d = get_draft(draft_id)
    if not d:
        raise KeyError(draft_id)
    prospect = {**d["prospect"], "email": email}
    with conn() as c:
        c.execute("UPDATE drafts SET prospect=?, updated_at=? WHERE id=?",
                  (json.dumps(prospect, ensure_ascii=False), now(), draft_id))
        c.execute("INSERT INTO draft_history(draft_id, version, subject, body, action, actor, created_at) VALUES (?,?,?,?,?,?,?)",
                  (draft_id, d["version"], d["subject"], d["body"], "recipient", "user", now()))
    return get_draft(draft_id)


def draft_history(draft_id: str) -> list[dict]:
    with conn() as c:
        rows = c.execute("SELECT version, action, actor, created_at, subject FROM draft_history WHERE draft_id=? ORDER BY id",
                         (draft_id,)).fetchall()
    return [dict(r) for r in rows]


# ---------- retours & métriques ----------
def add_feedback(session_id, draft_id, kind, message):
    with conn() as c:
        c.execute("INSERT INTO feedback(session_id, draft_id, kind, message, created_at) VALUES (?,?,?,?,?)",
                  (session_id, draft_id, kind, message, now()))


def list_feedback(limit=100):
    with conn() as c:
        return [dict(r) for r in c.execute("SELECT * FROM feedback ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]


def log_metric(session_id, intent, latency_ms, quality_score=None, regenerated=0, error=None):
    with conn() as c:
        c.execute("INSERT INTO metrics(session_id, intent, latency_ms, quality_score, regenerated, error, created_at) VALUES (?,?,?,?,?,?,?)",
                  (session_id, intent, latency_ms, quality_score, regenerated, error, now()))


def metrics_summary() -> dict:
    with conn() as c:
        r = c.execute("""SELECT COUNT(*) n, AVG(latency_ms) lat, AVG(quality_score) q,
                         SUM(regenerated) regen, SUM(CASE WHEN error IS NOT NULL THEN 1 ELSE 0 END) errs FROM metrics""").fetchone()
        by_status = {row["status"]: row["n"] for row in c.execute("SELECT status, COUNT(*) n FROM drafts GROUP BY status")}
    return {"requests": r["n"], "avg_latency_ms": round(r["lat"] or 0), "avg_quality": round(r["q"] or 0, 1),
            "regenerations": r["regen"] or 0, "errors": r["errs"] or 0, "drafts_by_status": by_status}
