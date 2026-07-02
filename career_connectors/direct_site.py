from __future__ import annotations

from urllib.parse import quote_plus


def _build_search_url(config: dict, query: str, location: str = "") -> str:
    """Build a direct official-career-site search URL.

    This connector intentionally does not use Google, SerpAPI, or job-board APIs.
    It gives the user a direct route into each company's official careers site.
    If a company has a known search URL pattern, we use it. Otherwise we fall
    back to the official careers landing page.
    """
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
    """Return a direct official-company-career-site search result.

    Some target companies do not expose a stable public ATS JSON feed that we
    can safely query from Streamlit. For those companies, this connector still
    keeps the workflow direct-to-company by creating a ranked result that opens
    the official company careers/search page.
    """
    query = (query or "").strip()
    location = (location or "").strip()
    url = _build_search_url(config, query, location)
    if not url:
        return []

    title = f"Search {company} careers"
    if query:
        title = f"Search {company}: {query}"

    description_parts = [
        f"Direct official career-site search for {company}.",
        "Open the apply link to view current postings directly on the company career site.",
    ]
    if query:
        description_parts.append(f"Search focus: {query}.")
    if location:
        description_parts.append(f"Preferred location: {location}.")

    return [{
        "source": "Direct Company Career Site",
        "source_query": query,
        "title": title,
        "company": company,
        "location": location,
        "description": " ".join(description_parts),
        "apply_link": url,
        "created": "",
        "salary_min": "",
        "salary_max": "",
    }]
