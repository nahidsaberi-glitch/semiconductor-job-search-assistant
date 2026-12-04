from __future__ import annotations

import re
import requests

from career_connectors.matching import rank_by_title
from utils.fetch_cache import cache_get, cache_set, make_key


def _fetch_postings(account: str) -> list[dict]:
    # Lever's API has no query/location params -- it always returns the full
    # posting list, filtered locally below. Cache on the account alone so one
    # fetch serves every query and location searched against this company.
    cache_key = make_key("lever_board", account)
    postings = cache_get(cache_key)
    if postings is not None:
        return postings
    url = f"https://api.lever.co/v0/postings/{account}"
    r = requests.get(url, params={"mode": "json"}, timeout=30)
    r.raise_for_status()
    postings = r.json()
    cache_set(cache_key, postings)
    return postings


def search_lever(company: str, config: dict, query: str, location: str = "", limit: int = 20) -> list[dict]:
    account = config["account"]
    postings = _fetch_postings(account)
    q = f"{query} {location}".lower().strip()

    jobs = []
    for p in postings:
        title = p.get("text", "")
        loc = p.get("categories", {}).get("location", "")
        desc = " ".join([p.get("descriptionPlain", ""), p.get("additionalPlain", "")]).strip()
        jobs.append((title, {
            "source": "Native Career Connector — Lever",
            "source_query": q,
            "title": title,
            "company": company,
            "location": loc,
            "description": desc[:4000],
            "apply_link": p.get("hostedUrl", ""),
            "created": "",
            "date_posted": "",
            "salary_min": "",
            "salary_max": "",
        }))
    return rank_by_title(jobs, query, limit)
