import argparse
import csv
import json
import time
from pathlib import Path

try:
    from scripts.adapters import FetchError, fetch_company_jobs
    from scripts.db import connect, upsert_company
    from scripts.utils import infer_domain_tags, is_vlsi_relevant, make_job_uid, utc_now_iso
except ModuleNotFoundError:
    from adapters import FetchError, fetch_company_jobs
    from db import connect, upsert_company
    from utils import infer_domain_tags, is_vlsi_relevant, make_job_uid, utc_now_iso

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
EXPORTS = ROOT / "exports"


def load_companies(csv_path: Path, mvp_only: bool = False):
    rows = list(csv.DictReader(open(csv_path, newline="", encoding="utf-8-sig")))
    out = []
    for r in rows:
        if mvp_only and str(r.get("mvp_batch", "")).strip() != "1":
            continue
        if str(r.get("active", "false")).lower() != "true" and not mvp_only:
            # in MVP mode we still allow explicit mvp rows
            continue
        out.append(r)
    return out


def export_json(conn, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = conn.execute(
        """
        SELECT j.*, c.name AS company, c.category, c.region, c.career_url AS company_career_url
        FROM jobs j JOIN companies c ON j.company_id = c.id
        WHERE j.is_active = 1
        ORDER BY j.first_seen_at DESC, c.name ASC, j.title ASC
        """
    ).fetchall()
    jobs = [dict(r) for r in rows]
    (out_dir / "jobs.json").write_text(json.dumps(jobs, ensure_ascii=False, indent=2), encoding="utf-8")

    new_rows = conn.execute(
        """
        SELECT j.*, c.name AS company, c.category, c.region
        FROM jobs j JOIN companies c ON j.company_id = c.id
        WHERE j.is_active = 1 AND j.is_new = 1
        ORDER BY c.name ASC, j.first_seen_at DESC
        """
    ).fetchall()
    new_jobs = [dict(r) for r in new_rows]
    (out_dir / "new_today.json").write_text(json.dumps(new_jobs, ensure_ascii=False, indent=2), encoding="utf-8")

    stats = {
        "generated_at": utc_now_iso(),
        "active_jobs": len(jobs),
        "new_jobs": len(new_jobs),
        "companies": conn.execute("SELECT COUNT(*) AS n FROM companies").fetchone()["n"],
        "active_companies": conn.execute("SELECT COUNT(*) AS n FROM companies WHERE is_active=1").fetchone()["n"],
    }
    (out_dir / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    return jobs, new_jobs, stats


def write_linkedin_draft(new_jobs, out_path: Path, limit: int = 10):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if not new_jobs:
        out_path.write_text("No new VLSI jobs found today.\n", encoding="utf-8")
        return
    lines = []
    lines.append(f"New VLSI jobs ({len(new_jobs)} found) - daily update")
    lines.append("")
    shown = new_jobs[:limit]
    by_company = {}
    for j in shown:
        by_company.setdefault(j["company"], []).append(j)
    for company, items in by_company.items():
        lines.append(f"{company}:")
        for j in items:
            loc = f" | {j['location']}" if j.get("location") else ""
            tags = f" [{j['domain_tags']}]" if j.get("domain_tags") else ""
            lines.append(f"- {j['title']}{loc}{tags}")
            lines.append(f"  {j['apply_url']}")
        lines.append("")
    if len(new_jobs) > limit:
        lines.append(f"+{len(new_jobs)-limit} more on the website.")
    lines.append("#VLSI #Semiconductor #ASIC #RTL #PhysicalDesign #Verification #Hiring")
    out_path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


def process_company(conn, company_row: dict, dry_run: bool = False, vlsi_only: bool = False):
    company_id = upsert_company(conn, company_row)
    now = utc_now_iso()

    try:
        fetched = fetch_company_jobs(company_row)
    except Exception as e:
        # Do not touch existing jobs/is_new flags on fetch failure.
        conn.execute(
            "INSERT INTO scrape_logs (company_id, scraped_at, jobs_found, new_jobs, status, error_message) VALUES (?,?,?,?,?,?)",
            (company_id, now, 0, 0, "failed", str(e)),
        )
        conn.execute("UPDATE companies SET last_scraped_at=? WHERE id=?", (now, company_id))
        return {"company": company_row["company"], "status": "failed", "error": str(e), "jobs_found": 0, "new_jobs": 0}

    # reset is_new flags only after a successful fetch (a "new" job is new in this run window)
    conn.execute("UPDATE jobs SET is_new = 0 WHERE company_id = ?", (company_id,))

    seen_uids = set()
    new_count = 0
    inserted = 0
    for job in fetched:
        title = (job.get("title") or "").strip()
        location = (job.get("location") or "").strip()
        apply_url = (job.get("apply_url") or "").strip()
        if not title or not apply_url:
            continue
        tags = infer_domain_tags(title, job.get("department") or "", job.get("description_snippet") or "")
        if vlsi_only and not (is_vlsi_relevant(title, job.get("department") or "", job.get("description_snippet") or "") or tags):
            continue
        uid = make_job_uid(company_row["company"], job.get("source_job_id"), title, location, apply_url)
        seen_uids.add(uid)
        existing = conn.execute("SELECT id FROM jobs WHERE job_uid=?", (uid,)).fetchone()
        if existing:
            conn.execute(
                """
                UPDATE jobs SET
                    source_job_id=COALESCE(?, source_job_id),
                    title=?, location=?, department=?, employment_type=?, workplace_type=?,
                    description_snippet=?, apply_url=?, posted_date=COALESCE(?, posted_date),
                    last_seen_at=?, is_active=1, is_new=0, domain_tags=?, raw_json=?, updated_at=CURRENT_TIMESTAMP
                WHERE job_uid=?
                """,
                (
                    job.get("source_job_id"), title, location, job.get("department"), job.get("employment_type"),
                    job.get("workplace_type"), (job.get("description_snippet") or "")[:1000], apply_url,
                    str(job.get("posted_date")) if job.get("posted_date") else None,
                    now, tags, json.dumps(job.get("raw"), ensure_ascii=False)[:20000], uid,
                ),
            )
        else:
            conn.execute(
                """
                INSERT INTO jobs (company_id, job_uid, source_job_id, title, location, department, employment_type, workplace_type,
                                  description_snippet, apply_url, posted_date, first_seen_at, last_seen_at, is_active, is_new, domain_tags, raw_json)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,1,1,?,?)
                """,
                (
                    company_id, uid, job.get("source_job_id"), title, location, job.get("department"), job.get("employment_type"),
                    job.get("workplace_type"), (job.get("description_snippet") or "")[:1000], apply_url,
                    str(job.get("posted_date")) if job.get("posted_date") else None,
                    now, now, tags, json.dumps(job.get("raw"), ensure_ascii=False)[:20000],
                ),
            )
            new_count += 1
            inserted += 1

    # mark missing jobs as inactive
    if seen_uids:
        placeholders = ",".join("?" for _ in seen_uids)
        params = [company_id, *seen_uids]
        conn.execute(
            f"UPDATE jobs SET is_active=0, is_new=0 WHERE company_id=? AND job_uid NOT IN ({placeholders})",
            params,
        )
    else:
        # If fetch returned nothing, don't mass-deactivate blindly; keep previous state.
        pass

    conn.execute(
        "INSERT INTO scrape_logs (company_id, scraped_at, jobs_found, new_jobs, status, error_message) VALUES (?,?,?,?,?,?)",
        (company_id, now, len(fetched), new_count, "success", None),
    )
    conn.execute("UPDATE companies SET last_scraped_at=? WHERE id=?", (now, company_id))
    return {"company": company_row["company"], "status": "success", "jobs_found": len(fetched), "new_jobs": new_count, "inserted": inserted}


def main():
    ap = argparse.ArgumentParser(description="Fetch VLSI jobs and export JSON")
    ap.add_argument("--db", default=str(DATA / "jobs.db"))
    ap.add_argument("--companies", default=str(DATA / "companies.csv"))
    ap.add_argument("--mvp-only", action="store_true", help="Only companies with mvp_batch=1")
    ap.add_argument("--company", help="Run only this company name")
    ap.add_argument("--vlsi-only", action="store_true", help="Keep only VLSI-relevant jobs (keyword/tag filter)")
    ap.add_argument("--delay", type=float, default=2.0, help="Seconds to wait between companies (polite rate limiting)")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    conn = connect(Path(args.db))
    try:
        companies = load_companies(Path(args.companies), mvp_only=args.mvp_only)
        if args.company:
            companies = [c for c in companies if c["company"].lower() == args.company.lower()]
        if not companies:
            print("No companies selected.")
            return 1

        results = []
        for i, c in enumerate(companies):
            print(f"==> {c['company']} ({c.get('source_type')})")
            res = process_company(conn, c, dry_run=args.dry_run, vlsi_only=args.vlsi_only)
            print(f"    {res}")
            results.append(res)
            if not args.dry_run:
                conn.commit()
            if i < len(companies) - 1 and args.delay > 0:
                time.sleep(args.delay)

        jobs, new_jobs, stats = export_json(conn, EXPORTS)
        write_linkedin_draft(new_jobs, EXPORTS / "linkedin_post_draft.txt")
        print("=== Summary ===")
        print(json.dumps({"stats": stats, "results": results}, indent=2))
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
