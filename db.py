""" SQLite storage for jobs, processed emails and settings. """

from __future__ import annotations

import json
import sqlite3

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).parent / "data" / "jobs.db"

STATUSES = [
    "new", "interested", "applied", "interview", "offer", "rejected" , "ignored"
    ]

DEFAULT_SETTINGS = {
    "keywords": ["python", "data", "analyst"],
    "required_keywords": [],
    "exclude_keywords": ["senior director", "unpaid", "commission only"],
    "exclude_companies": [],
    "locations": ["Sunderland", "Newcastle", "Remote"],
    "min_salary": 0,
    "remote_ok": True,
    "api_keywords": "python developer",
    "api_locations": "Sunderland",
    "api_distance_miles": 25,
    "email_senders": [], # Empty means all senders are allowed
    "email_days_back": 3,
}

SCHEMA = """
    CREATE TABLE IF NOT EXISTS jobs (
    id              INTEGER     PRIMARY KEY     AUTOINCREMENT,
    fingerprint     TEXT        UNIQUE          NOT NULL,
    title           TEXT        NOT NULL,
    company         TEXT        DEFAULT '',
    location        TEXT        DEFAULT '',
    salary_min      REAL,
    salary_max      REAL,
    salary_text     REAL,
    url             TEXT        DEFAULT '',
    description     TEXT        DEFAULT '',
    source          TEXT        DEFAULT '',
    status          TEXT        DEFAULT 'new',
    score           REAL        DEFAULT 0,
    score_notes     TEXT        DEFAULT '',
    notes           TEXT        DEFAULT '',
    posted_at       TEXT        DEFAULT '',
    found_at        TEXT        NOT NULL,
    updated_at      TEXT        NOT NULL,
    applied_at      TEXT        DEFAULT '',
    details_fetched INTEGER     DEFAULT 0
    );

CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
CREATE INDEX IF NOT EXISTS idx_jobs_score ON jobs(score);

CREATE TABLE IF NOT EXISTS emails (
    message_id      TEXT        PRIMARY KEY,
    subject         TEXT,
    sender          TEXT,
    received_at     TEXT,
    jobs_found      INTEGER     DEFAULT 0,
    processed_at    TEXT        NOT NULL
    );

CREATE TABLE IF NOT EXISTS settings (
    key             TEXT        PRIMARY KEY,
    value           TEXT        NOT NULL
    );
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with connect() as c:
        c.executescript(SCHEMA)


# Settings
def get_settings() -> dict:
    out = dict(DEFAULT_SETTINGS)
    with connect() as c:
        for row in c.execute("SELECT key, value FROM settings"):
            out[row["key"]] = json.loads(row["value"])
    return out


def save_settings(values: dict) -> None:
    with connect() as c:
        for key, value in values.items():
            c.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                (key, json.dumps(value)),
            )
