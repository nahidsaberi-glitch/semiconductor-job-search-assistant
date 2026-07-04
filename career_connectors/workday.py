from __future__ import annotations

import re
from typing import Any
from urllib.parse import urljoin

import requests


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


def _fetch_detail(config: dict, external_path: str, headers: dict) -> dict:
    if not external_path:
        return {}
    try:
        r = requests.get(_detail_endpoint(config, external_path), headers=headers, timeout=20)
        if r.status_code >= 400:
            return {}
        return r.json() if r.content else {}
    except Exception:
        return {}


def _normalize(company: str, config: dict, posting: dict, query: str, detail: dict | None = None) -> dict:
    detail = detail or {}
    title = (
        posting.get("title")
        or posting.get("jobTitle")
        or posting.get("descriptor")
        or detail.get("title")
        or detail.get("jobTitle")
        or ""
    )
    external_path = _external_path(posting) or _external_path(detail)
    apply_link = _apply_link(config, external_path)
    location = _location_from_posting(detail) or _location_from_posting(posting)

    description_parts = [
        _text(posting.get("bulletFields")),
        _text(posting.get("jobDescription")),
        _text(posting.get("description")),
        _text(detail.get("jobDescription")),
        _text(detail.get("description")),
        _text(detail.get("qualifications")),
        _text(detail.get("responsibilities")),
    ]
    description = _clean(" ".join(part for part in description_parts if part))[:6000]

    req_id = (
        posting.get("reqId")
        or posting.get("requisitionId")
        or posting.get("jobReqId")
        or detail.get("reqId")
        or detail.get("requisitionId")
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
        "created": posting.get("postedOn") or posting.get("startDate") or detail.get("postedOn") or "",
        "salary_min": "",
        "salary_max": "",
        "result_type": "job_posting",
    }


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
    # text query. Location is filtered later by the app, so use query only here.
    search_text = (query or "").strip()
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Origin": base_url,
        "Referer": config.get("site_url", base_url),
    }

    page_size = min(max(limit, 10), 50)
    offset = 0
    postings: list[dict] = []

    while len(postings) < limit and offset < 200:
        payload = {
            "appliedFacets": {},
            "limit": page_size,
            "offset": offset,
            "searchText": search_text,
        }
        r = requests.post(endpoint, json=payload, headers=headers, timeout=30)
        r.raise_for_status()
        data = r.json()
        page = data.get("jobPostings") or data.get("jobs") or data.get("postings") or []
        if not page:
            break
        postings.extend(page)
        if len(page) < page_size:
            break
        offset += page_size

    normalized: list[dict] = []
    seen_links: set[str] = set()
    for posting in postings[:limit]:
        external_path = _external_path(posting)
        detail = _fetch_detail(config, external_path, headers)
        job = _normalize(company, config, posting, search_text, detail)
        key = job.get("apply_link") or f"{job.get('title')}|{job.get('location')}"
        if key in seen_links:
            continue
        seen_links.add(key)
        normalized.append(job)

    return normalized
