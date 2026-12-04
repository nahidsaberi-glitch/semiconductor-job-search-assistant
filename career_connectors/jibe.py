"""Connector for career sites built on Jibe (e.g. careers.amd.com).

Jibe sites serve their job search from a public JSON endpoint,
{site}/api/jobs, which takes the same keywords/location the site's own
search box uses. Unlike Workday's feed it filters by location itself
(searching "San Jose, CA" returns San Jose and Santa Clara postings), so
the location is passed through and is part of the cache key.
"""
from __future__ import annotations

import re

import requests

from career_connectors.matching import rank_by_title
from utils.fetch_cache import cache_get, cache_set, make_key

_PAGE_SIZE = 100


def _clean(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", text).strip()


def search_jibe(company: str, config: dict, query: str, location: str = "", limit: int = 20) -> list[dict]:
    base_url = config["base_url"].rstrip("/")
    query = (query or "").strip()
    location = (location or "").strip()

    cache_key = make_key("jibe", base_url, query, location, str(limit))
    cached = cache_get(cache_key)
    if cached is not None:
        return cached

    params = {"keywords": query, "limit": _PAGE_SIZE}
    if location:
        params["location"] = location
    r = requests.get(
        f"{base_url}/api/jobs",
        params=params,
        headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"},
        timeout=30,
    )
    r.raise_for_status()

    job_path = config.get("job_path", "/careers-home/jobs")
    items = []
    for entry in r.json().get("jobs") or []:
        data = entry.get("data") or entry
        title = data.get("title") or ""
        slug = data.get("slug") or data.get("req_id")
        if not title or not slug:
            continue
        description = _clean(" ".join(
            str(data.get(k) or "") for k in ("description", "responsibilities", "qualifications")
        ))[:6000]
        items.append((title, {
            "source": "Native Career Connector — Jibe",
            "source_query": query,
            "title": title,
            "company": company,
            "location": data.get("full_location") or data.get("location_name") or "",
            "description": description,
            "apply_link": f"{base_url}{job_path}/{slug}?lang=en-us",
            "created": data.get("posted_date") or data.get("create_date") or "",
            "date_posted": data.get("posted_date") or data.get("create_date") or "",
            "salary_min": "",
            "salary_max": "",
            "result_type": "job_posting",
        }))

    jobs = rank_by_title(items, query, limit)
    cache_set(cache_key, jobs)
    return jobs
