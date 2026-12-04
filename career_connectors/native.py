from __future__ import annotations

from config import NATIVE_CAREER_CONNECTORS
from career_connectors.workday import search_workday
from career_connectors.greenhouse import search_greenhouse
from career_connectors.lever import search_lever
from career_connectors.jibe import search_jibe
from career_connectors.ashby import search_ashby
from career_connectors.amazon_jobs import search_amazon_jobs
from career_connectors.oracle_hcm import search_oracle_hcm
from career_connectors.adzuna_company import search_adzuna_company
from career_connectors.smartrecruiters import search_smartrecruiters
from career_connectors.successfactors_classic import search_successfactors_classic
from career_connectors.radancy import search_radancy
from career_connectors.apple import search_apple
from career_connectors.sitime import search_sitime
from career_connectors.direct_site import search_direct_career_site
from career_connectors.user_companies import load_user_company_connectors

CONNECTOR_FUNCTIONS = {
    "workday": search_workday,
    "greenhouse": search_greenhouse,
    "lever": search_lever,
    "jibe": search_jibe,
    "ashby": search_ashby,
    "amazon_jobs": search_amazon_jobs,
    "oracle_hcm": search_oracle_hcm,
    "adzuna_company": search_adzuna_company,
    "smartrecruiters": search_smartrecruiters,
    "successfactors_classic": search_successfactors_classic,
    "radancy": search_radancy,
    "apple": search_apple,
    "sitime_site": search_sitime,
    "direct_career_site": search_direct_career_site,
}


def all_native_connectors() -> dict[str, dict]:
    """Built-in connectors plus company URLs added by the user."""
    connectors = dict(NATIVE_CAREER_CONNECTORS)
    connectors.update(load_user_company_connectors())
    return connectors


def companies_with_native_connectors() -> list[str]:
    return sorted(all_native_connectors().keys())



def should_search_company_query(company: str, query: str) -> bool:
    """Avoid searching every company for another company's company-specific query.

    build_queries creates both generic role queries (for example, "test engineer")
    and company-prefixed queries (for example, "Intel test engineer").
    Native/direct company searches should run generic queries for every selected
    company, but a query that begins with a target company name should only be
    sent to that company. This keeps results cleaner and much faster.
    """
    q = (query or "").strip().lower()
    c = (company or "").strip().lower()
    if not q or not c:
        return True
    for known_company in all_native_connectors():
        known = known_company.lower()
        if q == known or q.startswith(known + " "):
            return known == c
    return True

def search_native_company(company: str, query: str, location: str = "", limit: int = 20) -> list[dict]:
    config = all_native_connectors().get(company)
    if not config:
        return []
    connector_type = config.get("type")
    fn = CONNECTOR_FUNCTIONS.get(connector_type)
    if not fn:
        return []
    return fn(company=company, config=config, query=query, location=location, limit=limit)
