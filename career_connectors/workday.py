from __future__ import annotations

import re
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.parse import urljoin

import requests

from career_connectors.matching import rank_by_title
from utils.fetch_cache import cache_get, cache_set, make_key

# Workday returns HTTP 429 when a single tenant gets too many concurrent
# requests — which easily happens here, since several queries against the
# same company can run in parallel (via utils/parallel.py's ThreadPoolExecutor)
# and each query fetches a detail page per posting on top of the list call.
# This throttles requests per company domain (serializing them with a small
# gap) and retries on 429 with backoff, while leaving *different* companies
# free to run fully in parallel — the actual bottleneck is per-tenant, not
# global.
_domain_locks: dict[str, threading.Lock] = defaultdict(threading.Lock)
_domain_last_call: dict[str, float] = defaultdict(float)
_MIN_INTERVAL_SECONDS = 0.2


def _throttled_request(method: str, url: str, domain_key: str, **kwargs: Any) -> requests.Response:
    lock = _domain_locks[domain_key]
    # The lock only guards the throttle bookkeeping (checking/recording the
    # last call time), not the network call itself -- holding it across the
    # full request/response round trip would force every request to a given
    # domain to complete fully before the next could even start, instead of
    # just being spaced apart at the start. For a query with 20 per-posting
    # detail fetches, that serialized full round trips end to end and could
    # stall the whole search for minutes on a slow company, looking like a
    # hang. Releasing the lock before the request lets requests to the same
    # domain overlap in flight once they're properly spaced.
    with lock:
        elapsed = time.monotonic() - _domain_last_call[domain_key]
        if elapsed < _MIN_INTERVAL_SECONDS:
            time.sleep(_MIN_INTERVAL_SECONDS - elapsed)
        _domain_last_call[domain_key] = time.monotonic()

    response = None
    for attempt in range(3):
        response = requests.request(method, url, **kwargs)
        # 429 is Workday's own rate limit; 5xx (including Cloudflare's
        # 520-524, seen as bursts of 521s) are usually brief outages that
        # succeed on a retry a few seconds later.
        if response.status_code != 429 and response.status_code < 500:
            break
        if attempt == 2:
            break
        retry_after = response.headers.get("Retry-After")
        wait_seconds = float(retry_after) if retry_after else (1.5 * (attempt + 1))
        time.sleep(wait_seconds)

    return response


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return " ".join(_text(v) for v in value.values())
    if isinstance(value, list):
        return " ".join(_text(v) for v in value)
    return str(value)


def _clean(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", text).strip()


def _location_from_posting(posting: dict) -> str:
    locations = []
    for key in ("locationsText", "location", "locations", "primaryLocation"):
        value = posting.get(key)
        if isinstance(value, str) and value:
            locations.append(value)
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, str):
                    locations.append(item)
                elif isinstance(item, dict):
                    locations.append(
                        item.get("descriptor")
                        or item.get("displayName")
                        or item.get("name")
                        or ""
                    )
        elif isinstance(value, dict):
            locations.append(
                value.get("descriptor")
                or value.get("displayName")
                or value.get("name")
                or ""
            )
    return ", ".join(dict.fromkeys([x for x in locations if x]))


def _external_path(posting: dict) -> str:
    path = posting.get("externalPath") or posting.get("external_path") or ""
    if path:
        return path
    for item in posting.get("bulletFields") or []:
        if isinstance(item, dict) and item.get("externalPath"):
            return item["externalPath"]
    return ""


def _apply_link(config: dict, external_path: str) -> str:
    if external_path:
        if external_path.startswith("http"):
            return external_path
        base = config.get("site_url") or config.get("base_url","")
        path = external_path if external_path.startswith("/") else "/" + external_path
        return base.rstrip("/") + path
    return (config.get("site_url") or config.get("base_url","")).rstrip("/")


def _detail_endpoint(config: dict, external_path: str) -> str:
    base_url = config["base_url"].rstrip("/")
    tenant = config["tenant"].strip("/")
    site = config["site"].strip("/")
    if not external_path.startswith("/"):
        external_path = "/" + external_path
    return f"{base_url}/wday/cxs/{tenant}/{site}{external_path}"


# A posting's detail page rarely changes and the same posting turns up for
# many queries ("test engineer", "product engineer", ...), so details are
# cached per posting for a day instead of re-fetched for every query.
_DETAIL_CACHE_SECONDS = 24 * 60 * 60


def _fetch_detail(config: dict, external_path: str, headers: dict) -> dict:
    if not external_path:
        return {}
    detail_key = make_key("workday_detail", config.get("base_url", ""), config.get("tenant", ""), external_path)
    cached = cache_get(detail_key, ttl_seconds=_DETAIL_CACHE_SECONDS)
    if cached is not None:
        return cached
    domain_key = config.get("base_url", "") + "|" + config.get("tenant", "")
    try:
        r = _throttled_request(
            "GET", _detail_endpoint(config, external_path), domain_key, headers=headers, timeout=20
        )
        if r.status_code >= 400:
            return {}
        detail = r.json() if r.content else {}
    except Exception:
        return {}
    cache_set(detail_key, detail, keep_seconds=_DETAIL_CACHE_SECONDS)
    return detail


def _normalize(company: str, config: dict, posting: dict, query: str, detail: dict | None = None) -> dict:
    detail = detail or {}
    detail_info = detail.get("jobPostingInfo") if isinstance(detail.get("jobPostingInfo"), dict) else detail
    title = (
        detail_info.get("title")
        or detail_info.get("jobTitle")
        or posting.get("title")
        or posting.get("jobTitle")
        or posting.get("descriptor")
        or ""
    )
    external_path = _external_path(posting) or _external_path(detail_info)
    apply_link = _apply_link(config, external_path)
    location = _location_from_posting(detail_info) or _location_from_posting(posting)

    description_parts = [
        _text(posting.get("bulletFields")),
        _text(posting.get("jobDescription")),
        _text(posting.get("description")),
        _text(detail_info.get("jobDescription")),
        _text(detail_info.get("description")),
        _text(detail_info.get("qualifications")),
        _text(detail_info.get("responsibilities")),
    ]
    description = _clean(" ".join(part for part in description_parts if part))[:6000]

    req_id = (
        posting.get("reqId")
        or posting.get("requisitionId")
        or posting.get("jobReqId")
        or detail_info.get("reqId")
        or detail_info.get("requisitionId")
        or ""
    )
    if req_id and req_id not in description:
        description = f"Req ID: {req_id}. {description}".strip()

    return {
        "source": "Native Career Connector — Workday",
        "source_query": query,
        "title": title,
        "company": company,
        "location": location,
        "description": description,
        "apply_link": apply_link,
        "created": detail_info.get("postedOn") or detail_info.get("startDate") or posting.get("postedOn") or posting.get("startDate") or "",
        "date_posted": detail_info.get("postedOn") or detail_info.get("startDate") or posting.get("postedOn") or posting.get("startDate") or "",
        "salary_min": "",
        "salary_max": "",
        "result_type": "job_posting",
    }


_FACET_CACHE_SECONDS = 24 * 60 * 60


def _location_terms(location: str) -> list[str]:
    """Place names a posting's Workday location facet should match."""
    from config import BAY_AREA_TERMS

    loc = (location or "").strip().lower()
    if not loc:
        return []
    if any(term in loc for term in BAY_AREA_TERMS):
        return list(BAY_AREA_TERMS)
    return [loc.split(",")[0].strip()]


def _location_facets(endpoint: str, domain_key: str, headers: dict, location: str) -> dict:
    """Workday's own location filter values for this search location.

    Without one, a search returns the best matches worldwide (Micron's top
    40 "product engineer" postings are all in Singapore, Malaysia, Boise...)
    and the few Bay Area postings never make the cut before the app's own
    location filter runs. Each tenant names its location facet differently
    ("locations", "locationCountry", "Location_Country", ...) and nests it
    differently, so find any location-like facet whose value names match.
    """
    terms = _location_terms(location)
    if not terms:
        return {}
    cache_key = make_key("workday_facets", endpoint)
    facets = cache_get(cache_key, ttl_seconds=_FACET_CACHE_SECONDS)
    if facets is None:
        try:
            r = _throttled_request(
                "POST", endpoint, domain_key,
                json={"appliedFacets": {}, "limit": 1, "offset": 0, "searchText": ""},
                headers=headers, timeout=30,
            )
            r.raise_for_status()
            facets = r.json().get("facets") or []
        except Exception:
            return {}
        cache_set(cache_key, facets, keep_seconds=_FACET_CACHE_SECONDS)

    applied: dict[str, list[str]] = {}

    def walk(entries: list) -> None:
        for facet in entries or []:
            param = str(facet.get("facetParameter") or "")
            for value in facet.get("values") or []:
                if "values" in value:
                    walk([value])
                    continue
                name = str(value.get("descriptor") or "").lower()
                if "location" in param.lower() and value.get("id") and any(t in name for t in terms):
                    applied.setdefault(param, []).append(value["id"])

    walk(facets)
    # Prefer the most specific facet (city-level lists have the most values).
    if len(applied) > 1:
        best = max(applied, key=lambda k: len(applied[k]))
        applied = {best: applied[best]}
    return applied


def search_workday(company: str, config: dict, query: str, location: str = "", limit: int = 20) -> list[dict]:
    """Search a public Workday CXS job feed and return real job postings.

    This connector uses the official Workday CXS JSON endpoint used by many
    company career sites. It fetches multiple pages and, when available, calls
    the posting detail endpoint to get a better description and apply link.
    """
    base_url = config["base_url"].rstrip("/")
    tenant = config["tenant"].strip("/")
    site = config["site"].strip("/")
    endpoint = f"{base_url}/wday/cxs/{tenant}/{site}/jobs"

    # Workday search is usually better when location is not merged into the
    # text query; location is applied as Workday's own location facet below.
    search_text = (query or "").strip()

    # Keyed by the location terms (not the exact text), so every Bay Area
    # city shares one cached entry per company+query.
    location_terms = ",".join(_location_terms(location))
    cache_key = make_key("workday", base_url, tenant, site, search_text, str(limit), location_terms)
    cached = cache_get(cache_key)
    if cached is not None:
        return cached

    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Origin": base_url,
        "Referer": config.get("site_url", base_url),
    }

    # Workday's CXS API rejects a "limit" (page size) above 20 with a 400
    # error -- this is capped independently of the overall `limit` requested
    # so raising `limit` (e.g. for broader coverage) still means more
    # postings fetched, via the pagination loop below issuing more pages of
    # <=20 each, rather than one oversized page Workday will reject outright.
    page_size = min(max(limit, 10), 20)
    offset = 0
    postings: list[dict] = []
    domain_key = f"{base_url}|{tenant}"

    applied_facets = _location_facets(endpoint, domain_key, headers, location)

    while len(postings) < limit and offset < 200:
        payload = {
            "appliedFacets": applied_facets,
            "limit": page_size,
            "offset": offset,
            "searchText": search_text,
        }
        r = _throttled_request("POST", endpoint, domain_key, json=payload, headers=headers, timeout=30)
        r.raise_for_status()
        data = r.json()
        page = data.get("jobPostings") or data.get("jobs") or data.get("postings") or []
        if not page:
            break
        postings.extend(page)
        if len(page) < page_size:
            break
        offset += page_size

    # Workday's full-text search matches descriptions too, so most postings it
    # returns don't have the query in their title and would be dropped by
    # the app's title filter anyway -- skip their detail fetch.
    postings = rank_by_title(
        [(str(p.get("title") or p.get("jobTitle") or ""), p) for p in postings[:limit]], search_text, limit,
    )
    paths = [_external_path(posting) for posting in postings]
    with ThreadPoolExecutor(max_workers=8) as pool:
        details = list(pool.map(lambda path: _fetch_detail(config, path, headers) if path else {}, paths))

    normalized: list[dict] = []
    seen_links: set[str] = set()
    for posting, external_path, detail in zip(postings, paths, details):
        if not external_path:
            continue
        detail_info = detail.get("jobPostingInfo") if isinstance(detail.get("jobPostingInfo"), dict) else detail
        # A missing/empty detail response usually means Workday removed or closed the posting.
        if not detail_info or not (detail_info.get("title") or detail_info.get("jobTitle")):
            continue
        job = _normalize(company, config, posting, search_text, detail)
        if not job.get("apply_link") or not job.get("title"):
            continue
        key = job.get("apply_link") or f"{job.get('title')}|{job.get('location')}"
        if key in seen_links:
            continue
        seen_links.add(key)
        normalized.append(job)

    cache_set(cache_key, normalized)
    return normalized
