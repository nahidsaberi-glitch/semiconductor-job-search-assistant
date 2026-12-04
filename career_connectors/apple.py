"""Connector for jobs.apple.com.

Apple's search page embeds its results as JSON in the page
(window.__staticRouterHydrationData), 20 per page. For a Bay Area search
the page is limited to Apple's Santa Clara Valley location; otherwise it
searches all US postings and the app's own location filter applies.
"""
from __future__ import annotations

import json
import re

import requests

from career_connectors.matching import rank_by_title
from career_connectors.workday import _location_terms
from utils.fetch_cache import cache_get, cache_set, make_key

_BASE = "https://jobs.apple.com/en-us"
_BAY_AREA_LOCATION = "santa-clara-valley-cupertino-SCV"
_MAX_PAGES = 3
_DATA_RE = re.compile(r'window\.__staticRouterHydrationData\s*=\s*JSON\.parse\((".*?")\);', re.S)


def _place(job: dict, bay_area: bool) -> str:
    places = []
    for loc in job.get("locations") or []:
        if not isinstance(loc, dict):
            continue
        place = ", ".join(x for x in (loc.get("city"), loc.get("stateProvince")) if x)
        places.append(place or loc.get("name") or "")
    places = [p for p in places if p]
    if bay_area and not any("," in p for p in places):
        # Bay Area-wide postings carry no city; the search was limited to
        # Apple's Santa Clara Valley (Cupertino) location.
        places.insert(0, "Cupertino, California")
    return "; ".join(dict.fromkeys(places))


def search_apple(company: str, config: dict, query: str, location: str = "", limit: int = 20) -> list[dict]:
    query = (query or "").strip()
    bay_area = bool(location) and len(_location_terms(location)) > 1
    cache_key = make_key("apple_jobs", query, "bay" if bay_area else "us", str(limit))
    cached = cache_get(cache_key)
    if cached is not None:
        return cached

    params = {"search": query, "location": _BAY_AREA_LOCATION if bay_area else "united-states-USA"}
    items = []
    for page in range(1, _MAX_PAGES + 1):
        r = requests.get(f"{_BASE}/search", params={**params, "page": page},
                         headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
        r.raise_for_status()
        match = _DATA_RE.search(r.text)
        if not match:
            break
        search = json.loads(json.loads(match.group(1))).get("loaderData", {}).get("search", {})
        results = search.get("searchResults") or []
        for job in results:
            title = job.get("postingTitle") or ""
            items.append((title, {
                "source": "Native Career Connector — Apple",
                "source_query": query,
                "title": title,
                "company": company,
                "location": _place(job, bay_area),
                "description": job.get("jobSummary") or "",
                "apply_link": f"{_BASE}/details/{job.get('positionId')}/{job.get('transformedPostingTitle') or ''}",
                "created": job.get("postDateInGMT") or "",
                "date_posted": job.get("postDateInGMT") or "",
                "salary_min": "",
                "salary_max": "",
                "result_type": "job_posting",
            }))
        if len(results) < 20 or page * 20 >= int(search.get("totalRecords") or 0):
            break

    jobs = rank_by_title(items, query, limit)
    cache_set(cache_key, jobs)
    return jobs
