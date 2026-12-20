import json
from typing import Dict, List
from urllib.parse import urljoin

import requests

try:
    from scripts.utils import clean_text
except ModuleNotFoundError:
    from utils import clean_text

HEADERS = {
    "User-Agent": "VLSI-Jobs-Tracker/0.1 (+respectful low-rate fetch; contact=local-script)",
    "Accept": "application/json, text/plain, */*",
}


class FetchError(RuntimeError):
    pass


def _get_json(url: str, params=None, timeout=30):
    resp = requests.get(url, params=params, headers=HEADERS, timeout=timeout)
    resp.raise_for_status()
    return resp.json()


def _post_json(url: str, payload: dict, timeout=30, retries=3):
    import time
    headers = {**HEADERS, "Content-Type": "application/json"}
    last_err = None
    for attempt in range(retries):
        resp = requests.post(url, json=payload, headers=headers, timeout=timeout)
        if resp.status_code == 429:
            last_err = requests.HTTPError(f"429 Too Many Requests for url: {url}", response=resp)
            wait = int(resp.headers.get("Retry-After", "0") or 0) or (2 ** attempt)
            time.sleep(min(wait, 10))
            continue
        resp.raise_for_status()
        return resp.json()
    if last_err:
        raise last_err
    raise FetchError(f"POST failed for {url}")


def _normalize_posted_date(value):
    # Lever uses ms epoch int; others may use ISO strings.
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        # heuristic: ms epoch
        if value > 10_000_000_000:
            from datetime import datetime, timezone
            return datetime.fromtimestamp(value / 1000, tz=timezone.utc).isoformat()
        if value > 0:
            from datetime import datetime, timezone
            return datetime.fromtimestamp(value, tz=timezone.utc).isoformat()
    return str(value)


def fetch_greenhouse(company: Dict) -> List[Dict]:
    board = (company.get("board_or_tenant") or "").strip()
    if not board:
        raise FetchError("Missing board_or_tenant for Greenhouse")
    url = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs"
    data = _get_json(url, params={"content": "false"})
    jobs = []
    for j in data.get("jobs", []):
        jobs.append({
            "source_job_id": str(j.get("id")) if j.get("id") is not None else None,
            "title": clean_text(j.get("title")),
            "location": clean_text((j.get("location") or {}).get("name")),
            "department": clean_text(((j.get("departments") or [{}])[0] or {}).get("name")),
            "apply_url": j.get("absolute_url") or "",
            "posted_date": _normalize_posted_date(j.get("first_published") or j.get("updated_at")),
            "employment_type": None,
            "workplace_type": None,
            "description_snippet": "",
            "raw": j,
        })
    return jobs


def fetch_lever(company: Dict) -> List[Dict]:
    slug = (company.get("board_or_tenant") or "").strip()
    if not slug:
        raise FetchError("Missing board_or_tenant for Lever")
    url = f"https://api.lever.co/v0/postings/{slug}"
    data = _get_json(url, params={"mode": "json"})
    jobs = []
    for j in data:
        cats = j.get("categories") or {}
        jobs.append({
            "source_job_id": j.get("id"),
            "title": clean_text(j.get("text")),
            "location": clean_text(cats.get("location")),
            "department": clean_text(cats.get("team") or cats.get("department")),
            "apply_url": j.get("hostedUrl") or j.get("applyUrl") or "",
            "posted_date": _normalize_posted_date(j.get("createdAt")),
            "employment_type": clean_text(cats.get("commitment")),
            "workplace_type": clean_text(cats.get("workplaceType")),
            "description_snippet": clean_text(j.get("descriptionPlain"))[:500],
            "raw": j,
        })
    return jobs


def fetch_workday(company: Dict, limit: int = 20, max_pages: int = 50) -> List[Dict]:
    tenant = (company.get("board_or_tenant") or "").strip()
    site = (company.get("site_name") or "").strip()
    if not tenant or not site:
        raise FetchError("Missing board_or_tenant or site_name for Workday")

    # board_or_tenant may be like 'broadcom.wd1' or 'broadcom'
    host = tenant if ".wd" in tenant else f"{tenant}.wd1"
    company_slug = host.split(".wd")[0]
    base = f"https://{host}.myworkdayjobs.com/wday/cxs/{company_slug}/{site}/jobs"
    # career_url used to build apply links
    career_base = (company.get("career_url") or f"https://{host}.myworkdayjobs.com/{site}").rstrip("/")

    jobs: List[Dict] = []
    offset = 0
    total = None
    for _ in range(max_pages):
        payload = {"appliedFacets": {}, "limit": limit, "offset": offset, "searchText": ""}
        data = _post_json(base, payload)
        postings = data.get("jobPostings", [])
        total = data.get("total", total)
        if not postings:
            break
        for j in postings:
            external_path = j.get("externalPath") or ""
            # externalPath usually like "/job/..." - build full apply URL
            if external_path.startswith("http"):
                apply_url = external_path
            elif external_path:
                apply_url = career_base + "/" + external_path.lstrip("/")
            else:
                apply_url = career_base
            bullet = j.get("bulletFields") or []
            source_job_id = str(bullet[0]) if bullet else (external_path or None)
            jobs.append({
                "source_job_id": source_job_id,
                "title": clean_text(j.get("title")),
                "location": clean_text(j.get("locationsText")),
                "department": None,
                "apply_url": apply_url,
                "posted_date": _normalize_posted_date(j.get("postedOn")),
                "employment_type": None,
                "workplace_type": None,
                "description_snippet": clean_text(j.get("subtitle"))[:500],
                "raw": j,
            })
        offset += len(postings)
        if total is not None and offset >= int(total):
            break
        if len(postings) < limit:
            break
    return jobs


def fetch_company_jobs(company: Dict) -> List[Dict]:
    source = (company.get("source_type") or "").strip().lower()
    ats = (company.get("ats_type") or "").strip().lower()
    if source == "greenhouse_api" or ats == "greenhouse":
        return fetch_greenhouse(company)
    if source == "lever_api" or ats == "lever":
        return fetch_lever(company)
    if source in ("workday_cxs", "workday_cxs_or_custom") or ats == "workday":
        return fetch_workday(company)
    raise FetchError(f"Unsupported source_type/ats_type: {company.get('source_type')} / {company.get('ats_type')}")
