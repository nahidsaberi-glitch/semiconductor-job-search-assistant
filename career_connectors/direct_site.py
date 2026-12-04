from __future__ import annotations

from urllib.parse import quote_plus


def _build_search_url(config: dict, query: str, location: str = "") -> str:
    site_url = config.get("site_url") or config.get("url") or config.get("career_url") or ""
    template = config.get("search_url_template")
    if template:
        return template.format(
            query=quote_plus(query or ""),
            location=quote_plus(location or ""),
            q=quote_plus(query or ""),
            loc=quote_plus(location or ""),
        )
    return site_url


def search_direct_career_site(company: str, config: dict, query: str, location: str = "", limit: int = 20) -> list[dict]:
    """Return a direct official company-career-site search link.

    This is a fallback for companies whose ATS does not expose a stable public
    JSON feed yet. It is intentionally marked as a career search link, not a job
    posting, so it will not outrank real postings from Workday/Greenhouse/Lever.
    """
    query = (query or "").strip()
    location = (location or "").strip()
    url = _build_search_url(config, query, location)
    if not url:
        return []

    return [{
        "source": "Official Career Search Link",
        "source_query": query,
        "title": f"Open {company} career search",
        "company": company,
        "location": location,
        "description": (
            f"Official {company} careers page. Use the apply link to view current postings directly on the company site."
        ),
        "apply_link": url,
        "created": "",
        "date_posted": "",
        "salary_min": "",
        "salary_max": "",
        "result_type": "career_search_link",
    }]
