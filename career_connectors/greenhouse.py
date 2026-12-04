from __future__ import annotations

import re
import requests

from career_connectors.matching import rank_by_title
from utils.fetch_cache import cache_get, cache_set, make_key


def _clean_html(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", text).strip()


def _fetch_board(board_token: str) -> list[dict]:
    # The Greenhouse API call itself has no query/location params -- it always
    # returns the whole board, which is then filtered locally below. So the
    # cache only needs to key on the board itself; one fetch serves every
    # query and location searched against this company.
    cache_key = make_key("greenhouse_board", board_token)
    jobs = cache_get(cache_key)
    if jobs is not None:
        return jobs
    url = f"https://api.greenhouse.io/v1/boards/{board_token}/jobs"
    r = requests.get(url, params={"content": "true"}, timeout=30)
    r.raise_for_status()
    jobs = r.json().get("jobs", [])
    cache_set(cache_key, jobs)
    return jobs


def search_greenhouse(company: str, config: dict, query: str, location: str = "", limit: int = 20) -> list[dict]:
    board_token = config["board_token"]
    jobs = _fetch_board(board_token)
    q = f"{query} {location}".lower().strip()

    normalized = []
    for job in jobs:
        title = job.get("title", "")
        offices = job.get("offices") or []
        loc = ", ".join(o.get("name", "") for o in offices if o.get("name")) or job.get("location", {}).get("name", "")
        content = _clean_html(job.get("content", ""))
        normalized.append((title, {
            "source": "Native Career Connector — Greenhouse",
            "source_query": q,
            "title": title,
            "company": company,
            "location": loc,
            "description": content[:4000],
            "apply_link": job.get("absolute_url", ""),
            "created": job.get("updated_at", ""),
            "date_posted": job.get("updated_at", ""),
            "salary_min": "",
            "salary_max": "",
        }))
    return rank_by_title(normalized, query, limit)
