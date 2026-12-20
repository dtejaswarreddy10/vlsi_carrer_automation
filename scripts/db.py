import sqlite3
from pathlib import Path

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS companies (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL UNIQUE,
    category        TEXT,
    region          TEXT,
    ats_type        TEXT,
    source_type     TEXT,
    career_url      TEXT,
    board_or_tenant TEXT,
    site_name       TEXT,
    priority_tier   INTEGER DEFAULT 3,
    is_active       INTEGER DEFAULT 1,
    mvp_batch       TEXT,
    verification_status TEXT,
    last_scraped_at TEXT,
    notes           TEXT,
    created_at      TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at      TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS jobs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id      INTEGER NOT NULL,
    job_uid         TEXT NOT NULL UNIQUE,
    source_job_id   TEXT,
    title           TEXT NOT NULL,
    location        TEXT,
    department      TEXT,
    employment_type TEXT,
    workplace_type  TEXT,
    description_snippet TEXT,
    apply_url       TEXT NOT NULL,
    posted_date     TEXT,
    first_seen_at   TEXT NOT NULL,
    last_seen_at    TEXT NOT NULL,
    is_active       INTEGER DEFAULT 1,
    is_new          INTEGER DEFAULT 1,
    domain_tags     TEXT,
    raw_json        TEXT,
    created_at      TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at      TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS scrape_logs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id      INTEGER,
    scraped_at      TEXT DEFAULT CURRENT_TIMESTAMP,
    jobs_found      INTEGER DEFAULT 0,
    new_jobs        INTEGER DEFAULT 0,
    status          TEXT,
    error_message   TEXT,
    FOREIGN KEY (company_id) REFERENCES companies(id)
);

CREATE INDEX IF NOT EXISTS idx_jobs_company_id ON jobs(company_id);
CREATE INDEX IF NOT EXISTS idx_jobs_last_seen ON jobs(last_seen_at);
CREATE INDEX IF NOT EXISTS idx_jobs_is_active ON jobs(is_active);
CREATE INDEX IF NOT EXISTS idx_jobs_is_new ON jobs(is_new);
CREATE UNIQUE INDEX IF NOT EXISTS idx_jobs_uid ON jobs(job_uid);
"""


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def upsert_company(conn: sqlite3.Connection, row: dict) -> int:
    conn.execute(
        """
        INSERT INTO companies (name, category, region, ats_type, source_type, career_url, board_or_tenant, site_name,
                               priority_tier, is_active, mvp_batch, verification_status, notes)
        VALUES (:company, :category, :region, :ats_type, :source_type, :career_url, :board_or_tenant, :site_name,
                :priority_tier, :is_active, :mvp_batch, :verification_status, :notes)
        ON CONFLICT(name) DO UPDATE SET
            category=excluded.category,
            region=excluded.region,
            ats_type=excluded.ats_type,
            source_type=excluded.source_type,
            career_url=excluded.career_url,
            board_or_tenant=excluded.board_or_tenant,
            site_name=excluded.site_name,
            priority_tier=excluded.priority_tier,
            is_active=excluded.is_active,
            mvp_batch=excluded.mvp_batch,
            verification_status=excluded.verification_status,
            notes=excluded.notes,
            updated_at=CURRENT_TIMESTAMP
        """,
        {
            "company": row["company"],
            "category": row.get("category"),
            "region": row.get("region"),
            "ats_type": row.get("ats_type"),
            "source_type": row.get("source_type"),
            "career_url": row.get("career_url"),
            "board_or_tenant": row.get("board_or_tenant"),
            "site_name": row.get("site_name"),
            "priority_tier": int(row.get("priority_tier") or 3),
            "is_active": 1 if str(row.get("active", "false")).lower() == "true" else 0,
            "mvp_batch": row.get("mvp_batch"),
            "verification_status": row.get("verification_status"),
            "notes": row.get("notes"),
        },
    )
    cur = conn.execute("SELECT id FROM companies WHERE name = ?", (row["company"],))
    return int(cur.fetchone()["id"])
