"""Connector for Oracle Recruiting Cloud career sites (e.g. Nokia).

The search list only says "United States" for location, so -- like
Workday -- each kept posting's detail record is fetched (cached for a day,
in parallel) to get the real work site and full description.
"""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor

import requests

from career_connectors.matching import rank_by_title
from career_connectors.workday import _location_terms
from utils.fetch_cache import cache_get, cache_set, make_key

_HEADERS = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
_DETAIL_CACHE_SECONDS = 24 * 60 * 60


def _clean(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", text).strip()


def _api(config: dict, resource: str) -> str:
    return f"{config['base_url'].rstrip('/')}/hcmRestApi/resources/latest/{resource}"


def _fetch_detail(config: dict, req_id: str) -> dict:
    key = make_key("oracle_hcm_detail", config["base_url"], req_id)
    cached = cache_get(key, ttl_seconds=_DETAIL_CACHE_SECONDS)
    if cached is not None:
        return cached
    try:
        r = requests.get(
            _api(config, "recruitingCEJobRequisitionDetails"),
            params={"expand": "all", "onlyData": "true",
                    "finder": f'ById;Id="{req_id}",siteNumber={config["site_number"]}'},
            headers=_HEADERS, timeout=30,
        )
        r.raise_for_status()
        detail = (r.json().get("items") or [{}])[0]
    except Exception:
        return {}
    cache_set(key, detail, keep_seconds=_DETAIL_CACHE_SECONDS)
    return detail


def _work_location(detail: dict, fallback: str) -> str:
    places = []
    for loc in (detail.get("workLocation") or []) + (detail.get("otherWorkLocations") or []):
        if isinstance(loc, dict):
            place = ", ".join(x for x in (loc.get("TownOrCity"), loc.get("Region2"), loc.get("Country")) if x)
            if place:
                places.append(place)
    return "; ".join(dict.fromkeys(places)) or fallback


def search_oracle_hcm(company: str, config: dict, query: str, location: str = "", limit: int = 20) -> list[dict]:
    query = (query or "").strip()
    terms = _location_terms(location)
    cache_key = make_key("oracle_hcm", config["base_url"], config["site_number"], query, ",".join(terms), str(limit))
    cached = cache_get(cache_key)
    if cached is not None:
        return cached

    items: list[dict] = []
    for offset in (0, 100, 200):
        r = requests.get(
            _api(config, "recruitingCEJobRequisitions"),
            params={"onlyData": "true", "expand": "requisitionList.secondaryLocations",
                    "finder": f'findReqs;siteNumber={config["site_number"]},keyword="{query}",limit=100,offset={offset}'},
            headers=_HEADERS, timeout=30,
        )
        r.raise_for_status()
        page = (r.json().get("items") or [{}])[0].get("requisitionList") or []
        items.extend(page)
        if len(page) < 100:
            break

    if terms:
        # Oracle can't filter by area itself (its location facet only lists
        # the 10 biggest sites), and a worldwide top 40 crowds out Bay Area
        # postings. Keep postings listed in the area, plus ones listed only
        # by country (e.g. Nokia's "United States"), whose real site comes
        # from the detail record below.
        def in_area(p: dict) -> bool:
            names = [p.get("PrimaryLocation") or ""] + [
                s.get("Name") or "" for s in p.get("secondaryLocations") or [] if isinstance(s, dict)
            ]
            text = " ".join(names).lower()
            return any(t in text for t in terms) or "," not in (p.get("PrimaryLocation") or "")
        items = [p for p in items if in_area(p)]
    postings = rank_by_title([(p.get("Title") or "", p) for p in items], query, limit)

    with ThreadPoolExecutor(max_workers=6) as pool:
        details = list(pool.map(lambda p: _fetch_detail(config, str(p.get("Id"))), postings))

    job_url = config["job_url_template"]
    jobs = []
    for posting, detail in zip(postings, details):
        description = _clean(" ".join(str(detail.get(k) or "") for k in (
            "ExternalDescriptionStr", "ExternalResponsibilitiesStr", "ExternalQualificationsStr",
        )) or posting.get("ShortDescriptionStr") or "")[:6000]
        jobs.append({
            "source": "Native Career Connector — Oracle",
            "source_query": query,
            "title": posting.get("Title") or "",
            "company": company,
            "location": _work_location(detail, posting.get("PrimaryLocation") or ""),
            "description": description,
            "apply_link": job_url.format(id=posting.get("Id")),
            "created": posting.get("PostedDate") or "",
            "date_posted": posting.get("PostedDate") or "",
            "salary_min": "",
            "salary_max": "",
            "result_type": "job_posting",
        })
    cache_set(cache_key, jobs)
    return jobs
