"""SQLite persistence for audit jobs and event history."""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

DATA = Path(os.getenv("FIELDNOTE_DATA") or Path(__file__).resolve().parent.parent / "data")
DB = DATA / "audits.sqlite"


def _connect(write: bool = True):
    DATA.mkdir(parents=True, exist_ok=True)
    uri = DB.resolve().as_uri() + ("" if write else "?mode=ro")
    db = sqlite3.connect(uri if not write else str(DB), uri=not write, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    return db


def init():
    with closing(_connect()) as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                input_json TEXT NOT NULL,
                result_json TEXT,
                prompt_json TEXT,
                step TEXT,
                error TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT NOT NULL,
                kind TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_events_job ON events(job_id, id);
            """
        )
        db.commit()


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def now() -> str:
    return datetime.now(UTC).isoformat()


def create_job(payload: dict) -> str:
    job_id = new_id()
    stamp = now()
    with closing(_connect()) as db:
        db.execute(
            "INSERT INTO jobs(id,status,input_json,created_at,updated_at) VALUES(?,?,?,?,?)",
            (job_id, "queued", json.dumps(payload), stamp, stamp),
        )
        db.commit()
    return job_id


def update_job(
    job_id: str,
    *,
    status: str | None = None,
    result: dict | None = None,
    prompt: dict | None = None,
    step: str | None = None,
    error: str | None = None,
    clear_prompt: bool = False,
):
    fields, values = [], []
    if status is not None:
        fields.append("status=?")
        values.append(status)
    if result is not None:
        fields.append("result_json=?")
        values.append(json.dumps(result))
    if clear_prompt:
        fields.append("prompt_json=NULL")
    elif prompt is not None:
        fields.append("prompt_json=?")
        values.append(json.dumps(prompt))
    if step is not None:
        fields.append("step=?")
        values.append(step)
    if error is not None:
        fields.append("error=?")
        values.append(error)
    fields.append("updated_at=?")
    values.append(now())
    values.append(job_id)
    with closing(_connect()) as db:
        db.execute(f"UPDATE jobs SET {', '.join(fields)} WHERE id=?", values)
        db.commit()


def get_job(job_id: str) -> dict | None:
    with closing(_connect()) as db:
        row = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not row:
        return None
    return {
        "id": row["id"],
        "status": row["status"],
        "input": json.loads(row["input_json"]),
        "result": json.loads(row["result_json"]) if row["result_json"] else None,
        "prompt": json.loads(row["prompt_json"]) if row["prompt_json"] else None,
        "step": row["step"],
        "error": row["error"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_jobs(limit: int = 30) -> list[dict]:
    with closing(_connect()) as db:
        rows = db.execute(
            "SELECT id,status,input_json,step,created_at,updated_at FROM jobs ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    out = []
    for row in rows:
        inp = json.loads(row["input_json"])
        out.append(
            {
                "id": row["id"],
                "status": row["status"],
                "name": inp.get("name", ""),
                "step": row["step"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }
        )
    return out


def add_event(job_id: str, kind: str, payload: dict) -> int:
    stamp = now()
    with closing(_connect()) as db:
        cur = db.execute(
            "INSERT INTO events(job_id,kind,payload_json,created_at) VALUES(?,?,?,?)",
            (job_id, kind, json.dumps(payload), stamp),
        )
        db.commit()
        return int(cur.lastrowid)


def events_after(job_id: str, after_id: int = 0) -> list[dict]:
    with closing(_connect()) as db:
        rows = db.execute(
            "SELECT id,kind,payload_json,created_at FROM events WHERE job_id=? AND id>? ORDER BY id",
            (job_id, after_id),
        ).fetchall()
    return [
        {
            "id": row["id"],
            "kind": row["kind"],
            "payload": json.loads(row["payload_json"]),
            "created_at": row["created_at"],
        }
        for row in rows
    ]
