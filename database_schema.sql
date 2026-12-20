-- VLSI Jobs Tracker - Free Stack Database Schema
-- Compatible with SQLite, Supabase (Postgres), Cloudflare D1

-- ======================
-- 1. Companies Master
-- ======================
CREATE TABLE companies (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL UNIQUE,
    category        TEXT,
    region          TEXT,
    ats_type        TEXT,                 -- Workday, Greenhouse, Lever, Ashby, Eightfold, iCIMS, Custom
    career_url      TEXT,                 -- Exact careers page URL
    board_slug      TEXT,                 -- For Greenhouse/Lever/Ashby or Workday tenant
    priority_tier   INTEGER DEFAULT 3,    -- 1 = Start first
    is_active       BOOLEAN DEFAULT 1,
    last_scraped_at TIMESTAMP,
    notes           TEXT,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ======================
-- 2. Jobs Table (Core)
-- ======================
CREATE TABLE jobs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id      INTEGER NOT NULL,
    job_uid         TEXT NOT NULL UNIQUE, -- Hash or ATS native ID
    title           TEXT NOT NULL,
    location        TEXT,
    department      TEXT,
    employment_type TEXT,                 -- Full-time, Intern, Contract
    workplace_type  TEXT,                 -- Onsite, Hybrid, Remote
    description     TEXT,                 -- Optional (can store summary only to save space)
    apply_url       TEXT NOT NULL,
    posted_date     DATE,                 -- From ATS if available
    first_seen_at   TIMESTAMP NOT NULL,   -- When we first discovered it
    last_seen_at    TIMESTAMP NOT NULL,   -- Last successful scrape that saw it
    is_active       BOOLEAN DEFAULT 1,    -- False when job disappears from portal
    is_new          BOOLEAN DEFAULT 1,    -- True only on the day it first appears
    domain_tags     TEXT,                 -- Comma separated: RTL,Verification,PD,DFT,Analog etc.
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE
);

-- ======================
-- 3. Scrape Logs
-- ======================
CREATE TABLE scrape_logs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id      INTEGER,
    scraped_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    jobs_found      INTEGER DEFAULT 0,
    new_jobs        INTEGER DEFAULT 0,
    status          TEXT,                 -- success, failed, partial
    error_message   TEXT,
    
    FOREIGN KEY (company_id) REFERENCES companies(id)
);

-- ======================
-- Indexes for Performance
-- ======================
CREATE INDEX idx_jobs_company_id ON jobs(company_id);
CREATE INDEX idx_jobs_first_seen ON jobs(first_seen_at);
CREATE INDEX idx_jobs_last_seen ON jobs(last_seen_at);
CREATE INDEX idx_jobs_is_active ON jobs(is_active);
CREATE INDEX idx_jobs_is_new ON jobs(is_new);
CREATE UNIQUE INDEX idx_jobs_uid ON jobs(job_uid);
CREATE INDEX idx_companies_priority ON companies(priority_tier);
CREATE INDEX idx_companies_ats ON companies(ats_type);

-- ======================
-- Helpful Views
-- ======================
CREATE VIEW v_active_jobs AS
SELECT 
    j.id,
    c.name AS company,
    j.title,
    j.location,
    j.apply_url,
    j.first_seen_at,
    j.is_new,
    j.domain_tags
FROM jobs j
JOIN companies c ON j.company_id = c.id
WHERE j.is_active = 1;

CREATE VIEW v_new_jobs_today AS
SELECT *
FROM v_active_jobs
WHERE date(first_seen_at) = date('now');
