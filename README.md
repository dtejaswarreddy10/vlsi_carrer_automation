# VLSI Career Automation (MVP)

Goal: fetch VLSI jobs daily from company career portals, store/detect new jobs, show them on a free webpage, and post **only new jobs** to LinkedIn (semi-automated first).

## Current status (step-by-step)

- [x] **Step 1 — Canonical company list created**
  - Merged `VLSI_Top100_Companies.csv` + `VLSI_Tier1_Career_Portals.csv` into `data/companies.csv`
  - Deduped duplicates (`Cirrus Logic`, `OmniVision/Will Semiconductor`) (100 -> 98 rows)
  - Added fields: `source_type`, `board_or_tenant`, `site_name`, `active`, `verification_status`, `mvp_batch`
- [ ] **Step 2 — MVP adapters + runner (first 5 companies)**
- [ ] **Step 3 — Run locally twice to confirm "new jobs" detection**
- [ ] **Step 4 — GitHub Actions daily cron + JSON export**
- [ ] **Step 5 — Static webpage (search/filter + "New today")**
- [ ] **Step 6 — LinkedIn post draft generator (manual posting first)**

## MVP batch (start small)
Configured as `mvp_batch=1` in `data/companies.csv`:
- Broadcom (Workday) - clear endpoint pattern
- Intel (Workday) - clear endpoint pattern
- Analog Devices (Workday) - clear endpoint pattern
- Marvell Technology (Workday) - clear endpoint pattern
- Micron Technology (Eightfold) - stretch (needs endpoint verification)

> Note: ATS endpoints/configs are marked `config_unverified` / `needs_manual_check` until tested against the live portal. A quick environment test returned HTTP 429 from some Workday endpoints, so live verification should be done from a normal network/GitHub Actions runner.

## Free stack (planned)
- **Fetch**: Python script (requests; Playwright only when needed)
- **Schedule**: GitHub Actions cron (daily)
- **Store**: SQLite (`data/jobs.db`) + JSON exports (`exports/*.json`) committed to repo
- **Web**: Static site (GitHub Pages) reading JSON, client-side search/filter
- **LinkedIn**: auto-generate `exports/linkedin_post_draft.txt`; manual posting first (safe/free)

## Design rules
- Store full list on website; post only *new* jobs to LinkedIn.
- Prefer ATS native job IDs for dedupe; fallback to stable hash.
- Polite crawling (timeouts, retries/backoff, low rate, clear UA).
- Keep only needed fields (title, location, apply URL, posted date, company).
- Log every scrape run (`scrape_logs`) for debugging.

## Repo layout
- `data/companies.csv` - canonical company/ATS config
- `data/jobs.db` - SQLite DB (generated)
- `scripts/` - fetchers/adapters/runner
- `exports/` - JSON + LinkedIn draft outputs for the website
- `web/` - static webpage
- `database_schema.sql` - reference schema

## Next action
Implement Step 2: adapter framework (`workday`, `greenhouse`, `lever`) + runner that reads `data/companies.csv`, upserts jobs into SQLite, and exports JSON.
