"""Connector for SmartRecruiters career sites (Renesas, Kioxia, Bosch).

Uses SmartRecruiters' public posting API. The search list has no
description, so each kept posting's detail is fetched (cached for a day,
in parallel) -- only for postings in the search area, to keep calls low.
"""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor

import requests

from career_connectors.matching import rank_by_title
from career_connectors.workday import _location_terms
from utils.fetch_cache import cache_get, cache_set, make_key

_API = "https://api.smartrecruiters.com/v1/companies"
_DETAIL_CACHE_SECONDS = 24 * 60 * 60


def _clean(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", text).strip()


def _place(posting: dict) -> str:
    loc = posting.get("location") or {}
    return ", ".join(x for x in (loc.get("city"), loc.get("region"), (loc.get("country") or "").upper()) if x)


def _fetch_detail(company_id: str, posting_id: str) -> dict:
    key = make_key("smartrecruiters_detail", company_id, posting_id)
    cached = cache_get(key, ttl_seconds=_DETAIL_CACHE_SECONDS)
    if cached is not None:
        return cached
    try:
        r = requests.get(f"{_API}/{company_id}/postings/{posting_id}", timeout=30)
        r.raise_for_status()
        detail = r.json()
    except Exception:
        return {}
    cache_set(key, detail, keep_seconds=_DETAIL_CACHE_SECONDS)
    return detail


def search_smartrecruiters(company: str, config: dict, query: str, location: str = "", limit: int = 20) -> list[dict]:
    company_id = config["company_id"]
    query = (query or "").strip()
    terms = _location_terms(location)
    cache_key = make_key("smartrecruiters", company_id, query, ",".join(terms), str(limit))
    cached = cache_get(cache_key)
    if cached is not None:
        return cached

    postings: list[dict] = []
    for offset in (0, 100, 200):
        r = requests.get(
            f"{_API}/{company_id}/postings",
            params={"q": query, "limit": 100, "offset": offset, "country": config.get("country", "us")},
            timeout=30,
        )
        r.raise_for_status()
        page = r.json().get("content") or []
        postings.extend(page)
        if len(page) < 100:
            break

    if terms:
        postings = [p for p in postings if any(t in _place(p).lower() for t in terms)]
    postings = rank_by_title([(p.get("name") or "", p) for p in postings], query, limit)

    with ThreadPoolExecutor(max_workers=6) as pool:
        details = list(pool.map(lambda p: _fetch_detail(company_id, str(p.get("id"))), postings))

    jobs = []
    for posting, detail in zip(postings, details):
        sections = ((detail.get("jobAd") or {}).get("sections") or {})
        description = _clean(" ".join(
            str((sections.get(k) or {}).get("text") or "") for k in ("jobDescription", "qualifications", "additionalInformation")
        ))[:6000]
        jobs.append({
            "source": "Native Career Connector — SmartRecruiters",
            "source_query": query,
            "title": posting.get("name") or "",
            "company": company,
            "location": _place(posting),
            "description": description,
            "apply_link": detail.get("postingUrl") or f"https://jobs.smartrecruiters.com/{company_id}/{posting.get('id')}",
            "created": posting.get("releasedDate") or "",
            "date_posted": posting.get("releasedDate") or "",
            "salary_min": "",
            "salary_max": "",
            "result_type": "job_posting",
        })
    cache_set(cache_key, jobs)
    return jobs
