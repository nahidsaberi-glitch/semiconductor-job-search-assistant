"""Connector for Radancy (TalentBrew) career sites (e.g. careers.synopsys.com).

The site's own search page loads results from /search-jobs/results, which
returns the result list as an HTML fragment inside JSON; titles, links and
locations are read from it. The location text is often vague ("United
States Off-site"), but each job link carries its city
("/job/sunnyvale/..."), which is used when the text names no city.
"""
from __future__ import annotations

import html
import re

import requests

from career_connectors.matching import rank_by_title
from utils.fetch_cache import cache_get, cache_set, make_key

_ITEM_RE = re.compile(
    r'<a[^>]+href="(/job/([^/"]+)/[^"]+)"[^>]*>\s*<h2[^>]*>(.*?)</h2>.*?class="job-location"[^>]*>(.*?)</span>',
    re.S,
)


def _text(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def search_radancy(company: str, config: dict, query: str, location: str = "", limit: int = 20) -> list[dict]:
    base = config["base_url"].rstrip("/")
    query = (query or "").strip()
    location = (location or "").strip()
    cache_key = make_key("radancy", base, query, location, str(limit))
    cached = cache_get(cache_key)
    if cached is not None:
        return cached

    r = requests.get(
        f"{base}/search-jobs/results",
        params={
            "ActiveFacetID": 0, "CurrentPage": 1, "RecordsPerPage": 100,
            "Keywords": query, "Location": location, "Distance": 50,
            "SearchResultsModuleName": "Search Results", "SearchFiltersModuleName": "Search Filters",
            "SortCriteria": 0, "SortDirection": 0, "SearchType": 5,
        },
        headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json", "X-Requested-With": "XMLHttpRequest"},
        timeout=30,
    )
    r.raise_for_status()
    fragment = r.json().get("results") or ""

    items = []
    for href, city_slug, title_html, loc_html in _ITEM_RE.findall(fragment):
        title = _text(title_html)
        loc = _text(loc_html)
        if "," not in loc:
            city = city_slug.replace("-", " ").title()
            loc = f"{city}; {loc}" if loc else city
        items.append((title, {
            "source": "Native Career Connector — Radancy",
            "source_query": query,
            "title": title,
            "company": company,
            "location": loc,
            "description": "",
            "apply_link": base + href,
            "created": "",
            "date_posted": "",
            "salary_min": "",
            "salary_max": "",
            "result_type": "job_posting",
        }))

    jobs = rank_by_title(items, query, limit)
    cache_set(cache_key, jobs)
    return jobs
