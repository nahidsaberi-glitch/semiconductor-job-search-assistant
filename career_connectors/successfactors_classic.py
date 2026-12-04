"""Connector for classic SAP SuccessFactors career sites (e.g. Teradyne).

These sites render search results as plain HTML (25 per page) at
/search/?q=...&startrow=N, so the job titles, links and locations are read
from the page. Newer SuccessFactors sites load results from a
token-protected feed instead and are not supported.
"""
from __future__ import annotations

import html
import re

import requests

from career_connectors.matching import rank_by_title
from utils.fetch_cache import cache_get, cache_set, make_key

_PAGE_SIZE = 25
_MAX_PAGES = 4
_ROW_RE = re.compile(r'<tr class="data-row[^"]*"[^>]*>(.*?)</tr>', re.S)
_LINK_RE = re.compile(r'class="jobTitle-link[^"]*"[^>]*href="([^"]+)"[^>]*>([^<]+)<')
_LOC_RE = re.compile(r'class="jobLocation"[^>]*>\s*([^<]+?)\s*<')
_DATE_RE = re.compile(r'class="jobDate"[^>]*>\s*([^<]+?)\s*<')


def search_successfactors_classic(company: str, config: dict, query: str, location: str = "", limit: int = 20) -> list[dict]:
    host = config["host"]
    query = (query or "").strip()
    cache_key = make_key("sf_classic", host, query, str(limit))
    cached = cache_get(cache_key)
    if cached is not None:
        return cached

    items = []
    seen: set[str] = set()
    for page in range(_MAX_PAGES):
        r = requests.get(
            f"https://{host}/search/",
            params={"q": query, "startrow": page * _PAGE_SIZE},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=30,
        )
        r.raise_for_status()
        rows = _ROW_RE.findall(r.text)
        for row in rows:
            link = _LINK_RE.search(row)
            if not link or link.group(1) in seen:
                continue
            seen.add(link.group(1))
            loc = _LOC_RE.search(row)
            date = _DATE_RE.search(row)
            title = html.unescape(link.group(2)).strip()
            items.append((title, {
                "source": "Native Career Connector — SuccessFactors",
                "source_query": query,
                "title": title,
                "company": company,
                "location": html.unescape(loc.group(1)).strip() if loc else "",
                "description": "",
                "apply_link": f"https://{host}{link.group(1)}",
                "created": date.group(1).strip() if date else "",
                "date_posted": date.group(1).strip() if date else "",
                "salary_min": "",
                "salary_max": "",
                "result_type": "job_posting",
            }))
        if len(rows) < _PAGE_SIZE:
            break

    jobs = rank_by_title(items, query, limit)
    cache_set(cache_key, jobs)
    return jobs
