"""
VLSI Jobs Fetcher - Free Stack Examples
=======================================
Supports:
- Greenhouse (public JSON API) - Easy
- Lever (public JSON API) - Easy
- Workday (basic example) - Medium
- Unique job detection logic

Requirements (free):
    pip install requests playwright
    playwright install chromium

Run daily via GitHub Actions (free) or local cron.
"""

import hashlib
import json
import requests
from datetime import datetime, timezone
from typing import List, Dict, Optional

# ============================================================
# 1. Unique Job ID Generator (Critical for detecting "new")
# ============================================================
def make_job_uid(company: str, title: str, location: str, apply_url: str) -> str:
    """Create a stable unique ID for a job."""
    raw = f"{company.strip().lower()}|{title.strip().lower()}|{location.strip().lower()}|{apply_url.strip()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


# ============================================================
# 2. Greenhouse Fetcher (Easiest - Public API)
# ============================================================
def fetch_greenhouse(board_slug: str) -> List[Dict]:
    """
    Example: board_slug = "stripe"  →  https://boards.greenhouse.io/stripe
    Public API, no key needed.
    """
    url = f"https://boards-api.greenhouse.io/v1/boards/{board_slug}/jobs"
    params = {"content": "true"}  # include description
    headers = {"User-Agent": "VLSI-Jobs-Tracker/1.0 (educational)"}
    
    resp = requests.get(url, params=params, headers=headers, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    
    jobs = []
    for j in data.get("jobs", []):
        jobs.append({
            "title": j.get("title"),
            "location": j.get("location", {}).get("name", ""),
            "apply_url": j.get("absolute_url"),
            "department": (j.get("departments") or [{}])[0].get("name"),
            "posted_date": j.get("first_published") or j.get("updated_at"),
            "raw_id": str(j.get("id")),
        })
    return jobs


# ============================================================
# 3. Lever Fetcher (Also Public API)
# ============================================================
def fetch_lever(company_slug: str) -> List[Dict]:
    """
    Example: company_slug = "palantir"
    """
    url = f"https://api.lever.co/v0/postings/{company_slug}"
    params = {"mode": "json"}
    headers = {"User-Agent": "VLSI-Jobs-Tracker/1.0 (educational)"}
    
    resp = requests.get(url, params=params, headers=headers, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    
    jobs = []
    for j in data:
        cats = j.get("categories", {})
        jobs.append({
            "title": j.get("text"),
            "location": cats.get("location", ""),
            "apply_url": j.get("hostedUrl") or j.get("applyUrl"),
            "department": cats.get("team") or cats.get("department"),
            "posted_date": datetime.fromtimestamp(j.get("createdAt", 0)/1000, tz=timezone.utc).isoformat() if j.get("createdAt") else None,
            "raw_id": j.get("id"),
        })
    return jobs


# ============================================================
# 4. Workday Basic Example (Medium difficulty)
# ============================================================
def fetch_workday_basic(tenant: str, site: str = "External") -> List[Dict]:
    """
    Very basic Workday example.
    Real implementation usually needs:
    - Correct tenant (e.g. nvidia.wd5, intel.wd1, broadcom.wd1)
    - Correct site name
    - POST request with pagination
    - Sometimes cookies / CSRF
    
    This is a starting skeleton only.
    """
    # Example pattern (you must adjust per company):
    # https://nvidia.wd5.myworkdayjobs.com/wday/cxs/nvidia/NVIDIAExternalCareerSite/jobs
    
    base = f"https://{tenant}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs"
    
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; VLSI-Jobs-Tracker/1.0)",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    
    payload = {
        "appliedFacets": {},
        "limit": 20,
        "offset": 0,
        "searchText": "",
    }
    
    # Note: Real Workday often requires multiple pages + correct site name.
    # Many companies need Playwright for reliability.
    try:
        resp = requests.post(base, json=payload, headers=headers, timeout=30)
        if resp.status_code != 200:
            print(f"Workday returned {resp.status_code}. Consider Playwright.")
            return []
        data = resp.json()
        jobs = []
        for j in data.get("jobPostings", []):
            jobs.append({
                "title": j.get("title"),
                "location": j.get("locationsText", ""),
                "apply_url": j.get("externalPath") and f"https://{tenant}.myworkdayjobs.com{j.get('externalPath')}",
                "raw_id": j.get("bulletFields", [None])[0],
            })
        return jobs
    except Exception as e:
        print(f"Workday fetch failed: {e}")
        return []


# ============================================================
# 5. Main Processing Logic (Detect New Jobs)
# ============================================================
def process_company_jobs(
    company_name: str,
    fetched_jobs: List[Dict],
    existing_uids: set,          # set of job_uids already in DB
) -> Dict:
    """
    Compare fetched jobs with existing ones.
    Returns stats + list of truly new jobs.
    """
    now = datetime.now(timezone.utc).isoformat()
    new_jobs = []
    seen_uids = set()
    
    for job in fetched_jobs:
        uid = make_job_uid(
            company_name,
            job.get("title") or "",
            job.get("location") or "",
            job.get("apply_url") or ""
        )
        seen_uids.add(uid)
        
        if uid not in existing_uids:
            # This is a brand new job
            new_jobs.append({
                **job,
                "job_uid": uid,
                "first_seen_at": now,
                "last_seen_at": now,
                "is_new": True,
                "is_active": True,
            })
    
    return {
        "total_fetched": len(fetched_jobs),
        "new_count": len(new_jobs),
        "new_jobs": new_jobs,
        "seen_uids": seen_uids,   # use this to mark missing jobs as inactive
    }


# ============================================================
# Example Usage
# ============================================================
if __name__ == "__main__":
    print("=== Greenhouse Example ===")
    # gh_jobs = fetch_greenhouse("stripe")  # replace with real board
    # print(f"Found {len(gh_jobs)} jobs")
    
    print("\n=== Lever Example ===")
    # lever_jobs = fetch_lever("palantir")
    # print(f"Found {len(lever_jobs)} jobs")
    
    print("\n=== Workday Example (skeleton) ===")
    # wd_jobs = fetch_workday_basic("broadcom.wd1", "External_Career")
    
    print("\nReady. Start with Tier-1 companies that have clean Greenhouse/Lever first.")
    print("For Workday-heavy companies (NVIDIA, Intel, Broadcom, Marvell...) use Playwright for reliability.")
