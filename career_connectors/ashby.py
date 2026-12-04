"""Connector for Ashby job boards (jobs.ashbyhq.com/<board>).

Ashby's public posting API returns a company's whole board in one call, so
-- like Greenhouse/Lever -- it is cached per board and filtered locally.
"""
from __future__ import annotations

import requests

from career_connectors.matching import rank_by_title
from utils.fetch_cache import cache_get, cache_set, make_key


def _fetch_board(board: str) -> list[dict]:
    cache_key = make_key("ashby_board", board)
    jobs = cache_get(cache_key)
    if jobs is not None:
        return jobs
    r = requests.get(
        f"https://api.ashbyhq.com/posting-api/job-board/{board}",
        params={"includeCompensation": "true"},
        timeout=30,
    )
    r.raise_for_status()
    jobs = r.json().get("jobs", [])
    cache_set(cache_key, jobs)
    return jobs


def _location(job: dict) -> str:
    names = [job.get("location") or ""]
    for extra in job.get("secondaryLocations") or []:
        if isinstance(extra, dict):
            names.append(extra.get("location") or "")
    address = ((job.get("address") or {}).get("postalAddress") or {})
    if address.get("addressLocality"):
        names.append(", ".join(x for x in (address.get("addressLocality"), address.get("addressRegion")) if x))
    return "; ".join(dict.fromkeys(n for n in names if n))


def search_ashby(company: str, config: dict, query: str, location: str = "", limit: int = 20) -> list[dict]:
    items = []
    for job in _fetch_board(config["board"]):
        if job.get("isListed") is False:
            continue
        title = job.get("title") or ""
        compensation = (job.get("compensation") or {}).get("compensationTierSummary") or ""
        description = (job.get("descriptionPlain") or "")[:4000]
        if compensation:
            description = f"Compensation: {compensation}. {description}"
        items.append((title, {
            "source": "Native Career Connector — Ashby",
            "source_query": query,
            "title": title,
            "company": company,
            "location": _location(job),
            "description": description,
            "apply_link": job.get("jobUrl") or job.get("applyUrl") or "",
            "created": job.get("publishedAt") or "",
            "date_posted": job.get("publishedAt") or "",
            "salary_min": "",
            "salary_max": "",
            "result_type": "job_posting",
        }))
    return rank_by_title(items, query, limit)
