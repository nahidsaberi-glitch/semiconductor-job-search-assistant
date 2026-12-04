from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import requests


DATA_FILE = Path("data/user_companies.json")
_REACHABILITY_TIMEOUT_SECONDS = 6.0
_REACHABILITY_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; SemiconductorCareerAssistant/1.0)"}


def _ensure_scheme(url: str) -> str:
    value = (url or "").strip()
    if value and not value.lower().startswith(("http://", "https://")):
        value = "https://" + value
    return value


def normalize_career_url(url: str) -> str:
    value = _ensure_scheme(url)
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Please enter a valid company career-page URL.")
    return urlunparse((
        parsed.scheme.lower(),
        parsed.netloc.lower(),
        parsed.path or "/",
        "",
        parsed.query,
        "",
    ))


def _url_is_reachable(url: str) -> bool:
    """Confirm the URL actually resolves to something live, not just that it
    parses as a URL -- normalize_career_url alone would happily accept a
    typo'd domain like "broadcom11.com" since that's syntactically valid.
    """
    try:
        response = requests.head(
            url, timeout=_REACHABILITY_TIMEOUT_SECONDS, allow_redirects=True, headers=_REACHABILITY_HEADERS,
        )
        if response.status_code < 400:
            return True
        # Some servers reject HEAD requests outright (405/403) even though
        # the site is real -- fall back to a real GET before giving up.
        response = requests.get(
            url, timeout=_REACHABILITY_TIMEOUT_SECONDS, allow_redirects=True,
            headers=_REACHABILITY_HEADERS, stream=True,
        )
        return response.status_code < 400
    except requests.RequestException:
        return False


def _clean_company_name(value: str) -> str:
    value = re.sub(r"[-_]+", " ", value or "")
    value = re.sub(r"\s+", " ", value).strip()
    return " ".join(word.upper() if len(word) <= 3 else word.capitalize() for word in value.split())


def company_name_from_url(url: str) -> str:
    """Infer a readable company name from common ATS and career URL formats."""
    parsed = urlparse(normalize_career_url(url))
    host = parsed.netloc.lower().split(":")[0]
    path_parts = [part for part in parsed.path.split("/") if part]

    # Lever: jobs.lever.co/company
    if host.endswith("lever.co") and path_parts:
        return _clean_company_name(path_parts[0])

    # Greenhouse: boards.greenhouse.io/company or job-boards.greenhouse.io/company
    if "greenhouse.io" in host and path_parts:
        return _clean_company_name(path_parts[0])

    # SmartRecruiters: jobs.smartrecruiters.com/Company
    if host.endswith("smartrecruiters.com") and path_parts:
        return _clean_company_name(path_parts[0])

    # Workday: company.wd1.myworkdayjobs.com/SiteName
    if "myworkdayjobs.com" in host:
        first = host.split(".")[0]
        return _clean_company_name(first)

    labels = host.split(".")
    ignored = {"www", "jobs", "job", "careers", "career", "apply", "recruiting"}
    meaningful = [label for label in labels if label not in ignored]

    # Prefer the label immediately before the public suffix.
    if len(meaningful) >= 2:
        candidate = meaningful[-2]
    elif meaningful:
        candidate = meaningful[0]
    else:
        candidate = "Custom Company"

    return _clean_company_name(candidate)


def connector_from_url(url: str) -> dict:
    """Detect a supported ATS when possible; otherwise use a direct career link."""
    normalized = normalize_career_url(url)
    parsed = urlparse(normalized)
    host = parsed.netloc.lower()
    path_parts = [part for part in parsed.path.split("/") if part]

    if "myworkdayjobs.com" in host and path_parts:
        tenant = host.split(".")[0]
        site = path_parts[0]
        return {
            "type": "workday",
            "base_url": f"{parsed.scheme}://{parsed.netloc}",
            "tenant": tenant,
            "site": site,
            "site_url": f"{parsed.scheme}://{parsed.netloc}/{site}",
        }

    if "greenhouse.io" in host and path_parts:
        return {
            "type": "greenhouse",
            "board_token": path_parts[0],
            "site_url": normalized,
        }

    if host.endswith("lever.co") and path_parts:
        return {
            "type": "lever",
            "account": path_parts[0],
            "site_url": normalized,
        }

    return {
        "type": "direct_career_site",
        "site_url": normalized,
    }


def load_user_company_connectors() -> dict[str, dict]:
    try:
        if not DATA_FILE.exists():
            return {}
        payload = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            return {}
        return {
            str(name): dict(config)
            for name, config in payload.items()
            if isinstance(config, dict)
        }
    except Exception:
        return {}


def remove_user_company(name: str) -> None:
    """Delete a user-added company career-site connector, if present."""
    companies = load_user_company_connectors()
    if name not in companies:
        return
    del companies[name]
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    DATA_FILE.write_text(
        json.dumps(companies, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def _host(url: str) -> str:
    host = urlparse(str(url or "")).netloc.lower()
    return host[4:] if host.startswith("www.") else host


def save_user_company_url(url: str) -> tuple[str, dict]:
    normalized = normalize_career_url(url)
    if not _url_is_reachable(normalized):
        raise ValueError(
            "Couldn't reach that URL -- double-check it for typos (e.g. the domain doesn't seem to exist)."
        )
    name = company_name_from_url(normalized)
    config = connector_from_url(normalized)
    new_host = _host(normalized)

    companies = load_user_company_connectors()

    # A career URL on the same domain as an already-saved entry is the same
    # company even if the exact path/subdomain submitted differs slightly
    # (e.g. "broadcom.com" then later "www.broadcom.com/careers") -- reuse
    # that entry's name instead of creating a "Broadcom 2" duplicate.
    existing_match = next(
        (existing_name for existing_name, existing_config in companies.items()
         if new_host and _host(existing_config.get("site_url")) == new_host),
        None,
    )
    if existing_match:
        name = existing_match
    else:
        # Avoid silently overwriting a different company with the same inferred name.
        base_name = name
        suffix = 2
        while name in companies and companies[name].get("site_url") != config.get("site_url"):
            name = f"{base_name} {suffix}"
            suffix += 1

    companies[name] = config
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    DATA_FILE.write_text(
        json.dumps(companies, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return name, config
