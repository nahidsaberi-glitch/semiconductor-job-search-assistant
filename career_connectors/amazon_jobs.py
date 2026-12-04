"""Connector for one Amazon team on amazon.jobs (e.g. Annapurna Labs).

amazon.jobs has a public JSON search. The team's postings are fetched once
(searching the team name, then keeping only postings whose business
category or legal employer is that team) and cached, then filtered locally
per query like the Greenhouse/Lever boards.
"""
from __future__ import annotations

import re

import requests

from career_connectors.matching import rank_by_title
from utils.fetch_cache import cache_get, cache_set, make_key

_PAGE_SIZE = 100
_MAX_POSTINGS = 500


def _clean(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", text).strip()


def _belongs_to_team(job: dict, config: dict) -> bool:
    category = str(job.get("business_category") or "").lower()
    employer = str(job.get("company_name") or "").lower()
    return category == config["business_category"] or config["employer_contains"] in employer


def _fetch_team(config: dict) -> list[dict]:
    cache_key = make_key("amazon_jobs_team", config["base_query"])
    jobs = cache_get(cache_key)
    if jobs is not None:
        return jobs
    jobs = []
    for offset in range(0, _MAX_POSTINGS, _PAGE_SIZE):
        r = requests.get(
            "https://www.amazon.jobs/en/search.json",
            params={"base_query": config["base_query"], "result_limit": _PAGE_SIZE, "offset": offset},
            headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"},
            timeout=30,
        )
        r.raise_for_status()
        page = r.json().get("jobs") or []
        jobs.extend(job for job in page if _belongs_to_team(job, config))
        if len(page) < _PAGE_SIZE:
            break
    cache_set(cache_key, jobs)
    return jobs


def search_amazon_jobs(company: str, config: dict, query: str, location: str = "", limit: int = 20) -> list[dict]:
    items = []
    for job in _fetch_team(config):
        title = job.get("title") or ""
        description = _clean(" ".join(
            str(job.get(k) or "") for k in ("description", "basic_qualifications", "preferred_qualifications")
        ))[:4000]
        items.append((title, {
            "source": "Native Career Connector — Amazon Jobs",
            "source_query": query,
            "title": title,
            "company": company,
            "location": job.get("normalized_location") or job.get("location") or "",
            "description": description,
            "apply_link": "https://www.amazon.jobs" + (job.get("job_path") or ""),
            "created": job.get("posted_date") or "",
            "date_posted": job.get("posted_date") or "",
            "salary_min": "",
            "salary_max": "",
            "result_type": "job_posting",
        }))
    return rank_by_title(items, query, limit)
