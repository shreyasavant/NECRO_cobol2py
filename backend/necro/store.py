"""SQLite persistence for runs, ordered execution events and artifacts. Events are the source of
truth for the UI timeline: every stage shown in the interface corresponds to a persisted row."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from necro.programs import DATA_DIR

DB_PATH = DATA_DIR / "necro.sqlite"
_lock = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs(
  id TEXT PRIMARY KEY, program_id TEXT NOT NULL, mode TEXT NOT NULL, status TEXT NOT NULL,
  config TEXT NOT NULL, created_at REAL NOT NULL, finished_at REAL, summary TEXT);
CREATE TABLE IF NOT EXISTS events(
  run_id TEXT NOT NULL, seq INTEGER NOT NULL, ts REAL NOT NULL, agent TEXT NOT NULL,
  type TEXT NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(run_id, seq));
CREATE TABLE IF NOT EXISTS artifacts(
  run_id TEXT NOT NULL, name TEXT NOT NULL, content TEXT NOT NULL, PRIMARY KEY(run_id, name));
"""


def _conn() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB_PATH, timeout=30)
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    return c


def new_run(program_id: str, mode: str, config: dict[str, Any]) -> str:
    rid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
    with _lock, _conn() as c:
        c.execute("INSERT INTO runs VALUES(?,?,?,?,?,?,?,?)",
                  (rid, program_id, mode, "running", json.dumps(config), time.time(), None, None))
    return rid


def finish_run(rid: str, status: str, summary: dict[str, Any]) -> None:
    with _lock, _conn() as c:
        c.execute("UPDATE runs SET status=?, finished_at=?, summary=? WHERE id=?",
                  (status, time.time(), json.dumps(summary), rid))


def add_event(rid: str, agent: str, etype: str, payload: dict[str, Any]) -> dict[str, Any]:
    with _lock, _conn() as c:
        seq = (c.execute("SELECT COALESCE(MAX(seq),0)+1 FROM events WHERE run_id=?", (rid,)).fetchone()[0])
        ts = time.time()
        c.execute("INSERT INTO events VALUES(?,?,?,?,?,?)", (rid, seq, ts, agent, etype, json.dumps(payload, default=str)))
    return {"seq": seq, "ts": ts, "agent": agent, "type": etype, "payload": payload}


def events_since(rid: str, after: int = 0) -> list[dict[str, Any]]:
    with _lock, _conn() as c:
        rows = c.execute("SELECT * FROM events WHERE run_id=? AND seq>? ORDER BY seq", (rid, after)).fetchall()
    return [{"seq": r["seq"], "ts": r["ts"], "agent": r["agent"], "type": r["type"],
             "payload": json.loads(r["payload"])} for r in rows]


def put_artifact(rid: str, name: str, content: Any) -> None:
    with _lock, _conn() as c:
        c.execute("INSERT OR REPLACE INTO artifacts VALUES(?,?,?)", (rid, name, json.dumps(content, default=str)))


def get_artifact(rid: str, name: str) -> Any | None:
    with _lock, _conn() as c:
        r = c.execute("SELECT content FROM artifacts WHERE run_id=? AND name=?", (rid, name)).fetchone()
    return json.loads(r["content"]) if r else None


def list_artifacts(rid: str) -> list[str]:
    with _lock, _conn() as c:
        return [r["name"] for r in c.execute("SELECT name FROM artifacts WHERE run_id=? ORDER BY name", (rid,))]


def _run_row(r: sqlite3.Row) -> dict[str, Any]:
    return {"id": r["id"], "program_id": r["program_id"], "mode": r["mode"], "status": r["status"],
            "config": json.loads(r["config"]), "created_at": r["created_at"], "finished_at": r["finished_at"],
            "summary": json.loads(r["summary"]) if r["summary"] else None}


def get_run(rid: str) -> dict[str, Any] | None:
    with _lock, _conn() as c:
        r = c.execute("SELECT * FROM runs WHERE id=?", (rid,)).fetchone()
    return _run_row(r) if r else None


def list_runs(limit: int = 50) -> list[dict[str, Any]]:
    with _lock, _conn() as c:
        rows = c.execute("SELECT * FROM runs ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    return [_run_row(r) for r in rows]
