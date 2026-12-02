"""SQLite storage for finished audits, so a report can be fetched again by id."""
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from app.config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS audits (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    url           TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    pages_crawled INTEGER NOT NULL,
    overall_score REAL NOT NULL,
    report_json   TEXT NOT NULL
);
"""


def _connect() -> sqlite3.Connection:
    Path(settings.DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(SCHEMA)
    return conn


def save_audit(report: dict) -> int:
    with closing(_connect()) as conn, conn:
        cur = conn.execute(
            "INSERT INTO audits (url, created_at, pages_crawled, overall_score, report_json) VALUES (?,?,?,?,?)",
            (report["url"], report["created_at"], report["pages_crawled"], report["overall_score"],
             json.dumps(report)),
        )
        return cur.lastrowid


def get_audit(audit_id: int) -> dict | None:
    with closing(_connect()) as conn:
        row = conn.execute("SELECT id, report_json FROM audits WHERE id = ?", (audit_id,)).fetchone()
    if row is None:
        return None
    return {**json.loads(row["report_json"]), "id": row["id"]}


def list_audits(limit: int = 20) -> list[dict]:
    with closing(_connect()) as conn:
        rows = conn.execute("SELECT id, url, created_at, pages_crawled, overall_score FROM audits "
                            "ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]
