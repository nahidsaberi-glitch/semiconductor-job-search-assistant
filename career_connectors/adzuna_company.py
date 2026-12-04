"""Fallback for companies whose own career site has no public job feed.

Searches Adzuna once per company for postings that mention the company by
name near the search location, and keeps only those whose employer field
is that company. One call per company serves every query in a search (the
result is cached and filtered by title locally), so this costs far fewer
Adzuna calls than pairing the company with every role query.

Rows keep source "Adzuna" so the app treats them exactly like other Adzuna
postings (yellow rows, merged with direct-site postings when both exist).
"""
from __future__ import annotations

import re

from career_connectors.matching import rank_by_title
from job_sources.adzuna import normalize_adzuna_job, search_adzuna
from utils.fetch_cache import cache_get, cache_set, make_key

# Wide enough to cover the whole Bay Area from any city in it; the app's own
# location filter then applies the distance the user picked.
_FETCH_RADIUS_MILES = 60


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(name or "").lower())


def _fetch_company(config: dict, location: str) -> list[dict]:
    name = config["adzuna_phrase"]
    cache_key = make_key("adzuna_company", name, location)
    raw = cache_get(cache_key)
    if raw is None:
        raw = search_adzuna(
            name, location, results_per_page=50, distance_miles=_FETCH_RADIUS_MILES,
            fetch_second_page_if_full=True, phrase=True,
        )
        cache_set(cache_key, raw)
    employers = [_norm(e) for e in config["employer_names"]]
    return [
        job for job in raw
        if any(e and e in _norm((job.get("company") or {}).get("display_name")) for e in employers)
    ]


def search_adzuna_company(company: str, config: dict, query: str, location: str = "", limit: int = 20) -> list[dict]:
    items = []
    for raw in _fetch_company(config, location):
        if "do not apply" in str(raw.get("title") or "").lower():
            continue  # placeholder/test postings some employers leave up
        job = normalize_adzuna_job(raw, query)
        job["company"] = company
        items.append((job.get("title") or "", job))
    return rank_by_title(items, query, limit)
