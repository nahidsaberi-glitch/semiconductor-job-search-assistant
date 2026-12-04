import threading
import time

import requests
from utils.secrets import get_secret

# Running several Adzuna queries in parallel triggered widespread 429/503
# responses in practice, so — same pattern as career_connectors/workday.py —
# requests are serialized with a small gap and retried with backoff on
# transient failures, rather than trusting raw parallelism to be safe.
_adzuna_lock = threading.Lock()
_last_adzuna_call = [0.0]
_MIN_INTERVAL_SECONDS = 1.0


def _fetch_adzuna_page(
    query: str, location: str, country: str, results_per_page: int, distance_miles: int | None, page: int,
    industry_terms: str = "", phrase: bool = False,
) -> list[dict]:
    app_id = get_secret("ADZUNA_APP_ID")
    app_key = get_secret("ADZUNA_APP_KEY")
    if not app_id or not app_key:
        return []

    url = f"https://api.adzuna.com/v1/api/jobs/{country}/search/{page}"
    params = {
        "app_id": app_id,
        "app_key": app_key,
        "results_per_page": results_per_page,
        "where": location,
        "content-type": "application/json",
    }
    if industry_terms:
        # Adzuna is a general job board: "product engineer" alone returns
        # thousands of consumer-goods, medical and web jobs. Matching the
        # role as an exact phrase AND at least one industry word (e.g.
        # semiconductor, silicon, wafer) keeps it to chip-industry postings.
        params["what_phrase"] = query
        params["what_or"] = industry_terms
    elif phrase:
        params["what_phrase"] = query
    else:
        params["what"] = query
    if distance_miles:
        # Adzuna accepts distance in kilometers.
        params["distance"] = max(1, round(distance_miles * 1.60934))

    with _adzuna_lock:
        elapsed = time.monotonic() - _last_adzuna_call[0]
        if elapsed < _MIN_INTERVAL_SECONDS:
            time.sleep(_MIN_INTERVAL_SECONDS - elapsed)

        response = None
        for attempt in range(3):
            response = requests.get(url, params=params, timeout=20)
            if response.status_code not in (429, 503):
                break
            retry_after = response.headers.get("Retry-After")
            wait_seconds = float(retry_after) if retry_after else (2.0 * (attempt + 1))
            time.sleep(wait_seconds)

        _last_adzuna_call[0] = time.monotonic()

    response.raise_for_status()
    return response.json().get("results", [])


def search_adzuna(
    query: str, location: str, country: str = "us", results_per_page: int = 20,
    distance_miles: int | None = None, fetch_second_page_if_full: bool = False,
    industry_terms: str = "", phrase: bool = False,
):
    """Search Adzuna, optionally fetching a second page for deep result sets.

    A second page is only fetched when the first page came back completely
    full (== results_per_page), which implies more results likely exist --
    a query that returns fewer than a full page has nothing left to fetch,
    so this avoids doubling the request count for every query just to catch
    the minority with deep result sets.
    """
    page1 = _fetch_adzuna_page(query, location, country, results_per_page, distance_miles, page=1, industry_terms=industry_terms, phrase=phrase)
    if not fetch_second_page_if_full or len(page1) < results_per_page:
        return page1
    page2 = _fetch_adzuna_page(query, location, country, results_per_page, distance_miles, page=2, industry_terms=industry_terms, phrase=phrase)
    return page1 + page2

def normalize_adzuna_job(job: dict, source_query: str) -> dict:
    company = job.get("company", {}).get("display_name", "")
    location_info = job.get("location", {})
    # Adzuna's own display_name is a single pre-formatted string (its
    # geocoder already resolved it); manually re-joining the last three
    # entries of the area hierarchy could produce a garbled/inaccurate
    # result when that hierarchy has an unusual shape for a given posting.
    location = location_info.get("display_name") or ""
    if not location:
        location_parts = location_info.get("area", [])
        location = ", ".join(location_parts[-3:]) if location_parts else ""
    return {
        "source": "Adzuna",
        "source_query": source_query,
        "title": job.get("title", ""),
        "company": company,
        "location": location,
        "description": job.get("description", ""),
        "apply_link": job.get("redirect_url", ""),
        "created": job.get("created", ""),
        "date_posted": job.get("created", ""),
        "salary_min": job.get("salary_min", ""),
        "salary_max": job.get("salary_max", ""),
        # Adzuna's own industry classification (e.g. "Healthcare & Nursing
        # Jobs", "Retail Jobs") -- used downstream to down-weight postings
        # from unrelated industries that happen to share a literal keyword
        # (a hospital's "CT Scanning" posting matching a "scan" keyword).
        # Company connectors don't have an equivalent field, so this stays
        # empty for them and the downstream penalty simply never applies.
        "category": job.get("category", {}).get("label", ""),
    }
