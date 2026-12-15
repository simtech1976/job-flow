""" Postgres (Supabase) storage for jobs, processed emails and settings. """
from __future__ import annotations

import hashlib
import json
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

import psycopg
from psycopg.rows import dict_row


#DB_PATH = Path(__file__).parent / "data" / "jobs.db"
DATABASE_URL = os.getenv("DATABASE_URL", "")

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


# Query-string params that are pure tracking and should affect deduplication
TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "trk", "trkid", "refid", "trackingid", "src", "source", "ref", "eid",
    "lipi", "midtoken", "midsig", "otptoken", "alertid", "from", "tk",
}

# SCHEMA = """
#    CREATE TABLE IF NOT EXISTS jobs (
#    id              INTEGER     PRIMARY KEY     AUTOINCREMENT,
#    fingerprint     TEXT        UNIQUE          NOT NULL,
#    title           TEXT        NOT NULL,
#    company         TEXT        DEFAULT '',
#    location        TEXT        DEFAULT '',
#    salary_min      REAL,
#    salary_max      REAL,
#    salary_text     REAL,
#    url             TEXT        DEFAULT '',
#    description     TEXT        DEFAULT '',
#    source          TEXT        DEFAULT '',
#    status          TEXT        DEFAULT 'new',
#    score           REAL        DEFAULT 0,
#    score_notes     TEXT        DEFAULT '',
#    notes           TEXT        DEFAULT '',
#    posted_at       TEXT        DEFAULT '',
#    found_at        TEXT        NOT NULL,
#    updated_at      TEXT        NOT NULL,
#    applied_at      TEXT        DEFAULT '',
#    details_fetched INTEGER     DEFAULT 0
#    );

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,  -- ← was INTEGER ... AUTOINCREMENT
    fingerprint   TEXT UNIQUE NOT NULL,
    title         TEXT NOT NULL,
    company       TEXT DEFAULT '',
    location      TEXT DEFAULT '',
    salary_min    DOUBLE PRECISION,                                 -- ← was REAL
    salary_max    DOUBLE PRECISION,
    salary_text   TEXT DEFAULT '',
    url           TEXT DEFAULT '',
    description   TEXT DEFAULT '',
    source        TEXT DEFAULT '',
    status        TEXT DEFAULT 'new',
    score         DOUBLE PRECISION DEFAULT 0,
    score_notes   TEXT DEFAULT '',
    notes         TEXT DEFAULT '',
    posted_at     TEXT DEFAULT '',
    found_at      TEXT NOT NULL,
    updated_at    TEXT NOT NULL,
    applied_at    TEXT DEFAULT '',
    details_fetched INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
CREATE INDEX IF NOT EXISTS idx_jobs_score ON jobs(score);

CREATE TABLE IF NOT EXISTS emails (
    message_id    TEXT PRIMARY KEY,
    subject       TEXT,
    sender        TEXT,
    received_at   TEXT,
    jobs_found    INTEGER DEFAULT 0,
    processed_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
)
"""

def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# Local for SQlite testing
#@contextmanager
#def connect():
#    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
#    conn = sqlite3.connect(DB_PATH)
#    conn.row_factory = sqlite3.Row
#    try:
#        yield conn
#        conn.commit()
#    finally:
#        conn.close()

#def init_db() -> None:
#    with connect() as c:
#        c.executescript(SCHEMA)


@contextmanager
def connect():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL is not set — add it as a Codespaces secret (issue #7)")
    conn = psycopg.connect(DATABASE_URL, row_factory=dict_row)
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with connect() as c:
        for statement in SCHEMA.split(";"):
            if statement.strip():
                c.execute(statement)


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
                "INSERT INTO settings (key, value) VALUES (%s, %s) "
                "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                (key, json.dumps(value)),
            )


# Jobs
def normalise_url(url: str) -> str:
    if not url:
        return ""
    
    parts = urlsplit(url.strip())
    query = [
        (k, v) for k, v in parse_qsl(parts.query) if k.lower() not in TRACKING_PARAMS
        ]
    return urlunsplit((
        parts.scheme.lower(), 
        parts.netloc.lower(), 
        parts.path.rstrip('/'), 
        urlencode(query), 
        ""
        ))


def fingerprint(title: str, company: str, url: str = "") -> str:
    """ Same job seen via email + API should collapse into one entry. 
    Use a fingerprint to identify duplicates.
    title + company is primary key; URL is used only when company is unknown
    """

    title = " ".join(title.lower().split())
    company = " ".join((company or "").lower().split())
    basis = f"{title}|{company}" if company else f"{title}|{normalise_url(url)}"
    return hashlib.sha1(basis.encode()).hexdigest()


def upsert_job(job: dict) -> tuple[int, bool]:
    """ Insert a job if new. Returns (id, created). Fills blanks on existing rows. """

    fp = fingerprint(job["title"], job.get("company", ""), job.get("url", ""))
    ts = now_iso()
    with connect() as c:
        row = c.execute(f"SELECT * FROM jobs WHERE fingerprint=%s", (fp,)).fetchone()
        if row:
            # Fill in anything we didn't know before, never overwrite user data
            fills = {k: v for k, v in job.items()
                     if k in ("location", "salary_min", "salary_max", "salary_text",
                              "url", "description", "posted_at")
                     and v and not row[k]}
            if fills:
                sets = ", ".join(f"{k}=%s" for k in fills)
                c.execute(f"UPDATE jobs SET {sets}, updated_at=%s WHERE id=%s",
                          (*fills.values(), ts, row["id"]))
            return row["id"], False

        cols = ["fingerprint", "title", "company", "location", "salary_min", "salary_max",
                "salary_text", "url", "description", "source", "posted_at", "score",
                "score_notes", "found_at", "updated_at"]
        vals = [fp, job["title"], job.get("company", ""), job.get("location", ""),
                job.get("salary_min"), job.get("salary_max"), job.get("salary_text", ""),
                job.get("url", ""), job.get("description", ""), job.get("source", ""),
                job.get("posted_at", ""), job.get("score", 0), job.get("score_notes", ""),
                ts, ts]

        placeholders = ", ".join(["%s"] * len(cols))
        cur = c.execute(
            f"INSERT INTO jobs({', '.join(cols)}) VALUES({placeholders}) RETURNING id", vals)
        return cur.fetchone()["id"], True 



def update_job(job_id: int, **fields) -> None:
    if not fields:
        return
    
    fields["updated_at"] = now_iso()
    if fields.get("status") == "applied":
        fields.setdefault("applied_at", now_iso())
    sets = ", ".join(f"{k}=%s" for k in fields)
    with connect() as c:
        c.execute(f"UPDATE jobs SET {sets} WHERE id=%s", (*fields.values(), job_id))


def get_job(job_id: int) -> dict | None:
    with connect() as c:
        row = c.execute("SELECT * FROM jobs WHERE id=%s", (job_id,)).fetchone()
        return dict(row) if row else None


def list_jobs(statuses: list[str] | None = None, min_score: float | None = None, 
    search: str = "", limit: int = 1000) -> list[dict]:

    sql, args = "SELECT * FROM jobs WHERE 1=1", []
    if statuses:
        sql += " AND status = ANY(%s)"
        args.append(statuses)
    if min_score is not None:
        sql += " AND score >= %s"
        args.append(min_score)
    if search:
        sql += " AND (title ILIKE %s OR company ILIKE %s OR location ILIKE %s OR description ILIKE %s)"
        args += [f"%{search}%"] * 4
    sql += " ORDER BY score DESC, found_at DESC LIMIT %s"
    args.append(limit)
    with connect() as c:
        return [dict(r) for r in c.execute(sql, args)]


def status_counts() -> dict:
    with connect() as c:
        rows = c.execute("SELECT status, COUNT(*) n FROM jobs GROUP by status").fetchall()
    counts = {s: 0 for s in STATUSES}
    counts.update({r["status"]: r["n"] for r in rows})
    return counts


def delete_jobs(job_id: int) -> None:
    with connect() as c:
        c.execute("DELETE FROM jobs WHERE id=%s", (job_id,))

    
# Emails
def email_seen(message_id: str) -> bool:
    with connect() as c:
        return c.execute("SELECT 1 FROM emails WHERE message_id=%s", (message_id,)).fetchone() is not None


def mark_email(message_id: str, subject: str, sender: str, received_at: str, jobs_found: int) -> None:
    with connect() as c:
        c.execute(
            "INSERT INTO emails(message_id, subject, sender, received_at, jobs_found, processed_at) "
            "VALUES(%s, %s, %s, %s, %s, %s) "
            "ON CONFLICT(message_id) DO UPDATE SET jobs_found=excluded.jobs_found, "
            "processed_at=excluded.processed_at",
            (message_id, subject, sender, received_at, jobs_found, now_iso()),
        )


def email_stats() -> list[dict]:
    with connect() as c:
        return [dict(r) for r in c.execute(
            "SELECT sender, COUNT(*) emails, SUM(jobs_found) jobs FROM emails "
            "GROUP BY sender ORDER BY emails DESC"
        )]

