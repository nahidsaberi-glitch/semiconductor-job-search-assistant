from __future__ import annotations

import re
import base64
import hashlib
import html
import math
import json
import threading
import time
from pathlib import Path
from html.parser import HTMLParser
from typing import Any

import pandas as pd
import requests
import streamlit as st

from config import (
    TARGET_COMPANIES, GREEN_COMPANIES, CAREER_PATHS, CAREER_PATH_ROLE_QUERIES,
    ADZUNA_LOW_RELEVANCE_CATEGORIES,
)
from export.excel import to_excel_bytes
from job_sources.adzuna import search_adzuna, normalize_adzuna_job
from job_sources.queries import build_queries, make_search_links, make_google_site_search_links
from career_connectors.native import search_native_company, should_search_company_query, all_native_connectors
from career_connectors.user_companies import save_user_company_url, load_user_company_connectors, remove_user_company
from resume.parser import extract_resume_text
from resume.smart_apply import build_smart_apply_package, smart_apply_text, smart_apply_docx_bytes, safe_filename
from tracker.job_tracker import STATUSES, merge_jobs_with_tracker, update_job_status, tracker_summary, tracker_dataframe_records
from tracker.search_cache import save_last_search, load_last_search, clear_last_search
from utils.parallel import run_parallel
from utils.secrets import get_secret
from services.cover_letter_ai.service import generate_ai_cover_letter
from services.user_context import get_current_user
from utils.fetch_cache import cache_get, cache_set, make_key


st.set_page_config(
    page_title="Semiconductor Career Assistant",
    page_icon="🔎",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
    :root {
        --ink:#162033;
        --muted:#667085;
        --line:#d9dee8;
        --soft:#f6f8fb;
        --accent:#1a56db;
        --accent-dark:#123ea6;
        --accent-soft:#eaf1ff;
    }
    [data-testid="stSidebar"] {display:none;}
    [data-testid="stHeader"] {background:transparent;}
    .block-container {
        padding-top: 3.8rem !important;
        padding-bottom: 3rem;
        max-width: 1480px;
    }
    h1, h2, h3 {letter-spacing:-0.02em; color:var(--ink);}
    .sca-title {font-size:2rem;font-weight:800;line-height:1.15;margin:0 0 .25rem 0;color:var(--accent);}
    .sca-subtitle {font-size:1rem;color:var(--muted);margin:0 0 1.25rem 0;}
    div[data-testid="stTextInput"] input,
    div[data-testid="stSelectbox"] > div > div,
    div[data-testid="stMultiSelect"] > div > div {
        border-radius:10px !important;
        min-height:46px;
    }
    div[data-testid="stButton"] button {border-radius:10px;min-height:46px;font-weight:700;}
    div[data-testid="stButton"] button[kind="primary"],
    div[data-testid="stLinkButton"] a {background:var(--accent)!important;border-color:var(--accent)!important;color:white!important;}
    div[data-testid="stButton"] button[kind="primary"]:hover,
    div[data-testid="stLinkButton"] a:hover {background:var(--accent-dark)!important;border-color:var(--accent-dark)!important;}
    input[type="checkbox"] {accent-color:var(--accent)!important;}
    div[data-testid="stCheckbox"] label span[data-baseweb="checkbox"] > div {
        border-color:#98a2b3 !important;
        background:#ffffff !important;
        border-radius:3px !important;
    }
    div[data-testid="stCheckbox"] label span[data-baseweb="checkbox"] input:checked + div {
        background:var(--accent) !important;
        border-color:var(--accent) !important;
    }
    div[data-testid="stCheckbox"] label:hover span[data-baseweb="checkbox"] > div {
        border-color:var(--accent) !important;
    }
    div[data-testid="stPopover"] button {
        border-radius:999px !important;
        min-height:44px;
        border:1px solid var(--line) !important;
        background:white !important;
        color:var(--ink) !important;
        font-weight:650 !important;
    }
    div[data-testid="stPopover"] button:hover {border-color:var(--accent)!important;color:var(--accent)!important;}
    div[data-testid="stDataFrame"] {border:1px solid var(--line);border-radius:12px;overflow:hidden;}
    .details-card {border:1px solid var(--line);border-radius:14px;padding:18px;background:white;}
    .details-title {font-size:1.35rem;font-weight:800;color:var(--ink);line-height:1.25;margin-bottom:.3rem;}
    .details-meta {color:var(--muted);margin-bottom:1rem;}
    .section-label {font-size:.78rem;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);font-weight:800;margin-top:1rem;}
    .focus-note {color:var(--muted);font-size:.88rem;margin-top:.35rem;}
    /* Tab folder styling -- authored by ChatGPT (visual design), with
       !important added on properties that testing showed Streamlit's own
       tab defaults otherwise silently win over, plus an explicit font-size
       (the original had none, which would have quietly undone the earlier
       "make the tab text bigger" change). Shape/colors/spacing are
       otherwise unchanged from what was supplied. */
    div[role="tablist"] {
        display:flex !important;
        align-items:flex-end !important;
        gap:0 !important;
        overflow:visible !important;
        padding:18px 4px 0 !important;
        border-bottom:2px solid #cbd5e1 !important;
    }
    div[role="tablist"] button[data-baseweb="tab"] {
        position:relative;
        min-width:210px !important;
        min-height:112px !important;
        padding:14px 20px 10px 84px !important;
        margin-right:-20px !important;
        margin-top:8px !important;
        overflow:visible;
        border:1px solid #cbd5e1 !important;
        border-radius:16px 16px 8px 8px !important;
        /* background-color (not the "background" shorthand) deliberately --
           the shorthand resets background-image to none, which would wipe
           out the per-tab icon set via nth-child below. */
        background-color:#eef2f7 !important;
        background-repeat:no-repeat !important;
        background-position:24px center !important;
        background-size:52px 52px !important;
        color:#64748b !important;
        font-size:1.05rem !important;
        font-weight:700 !important;
        /* Two box-shadows (no blur) simulate a second folder sheet peeking
           out behind the front one -- the "two folds" look -- instead of a
           single flat card. Neutral gray-blue by default. */
        box-shadow:
            0 3px 8px rgba(15,23,42,.08),
            -8px -8px 0 0 #dbe6f5 !important;
        transition:background-color 160ms ease,color 160ms ease,box-shadow 160ms ease,border-color 160ms ease;
        z-index:1;
    }
    /* Later tabs overlap earlier ones -- each one needs to win the overlap
       against its left neighbor, so stacking order follows DOM order. */
    div[role="tablist"] button[data-baseweb="tab"]:nth-child(1) {z-index:4;}
    div[role="tablist"] button[data-baseweb="tab"]:nth-child(2) {z-index:3;}
    div[role="tablist"] button[data-baseweb="tab"]:nth-child(3) {z-index:2;}
    div[role="tablist"] button[data-baseweb="tab"]:nth-child(4) {z-index:1;}
    div[role="tablist"] button[data-baseweb="tab"]::before {
        content:"";
        position:absolute;
        top:-16px;
        left:16px;
        width:64px;
        height:20px;
        border:1px solid #cbd5e1;
        border-bottom:0;
        border-radius:12px 12px 0 0;
        /* background-color:inherit (not background:inherit) -- inheriting
           the full shorthand would also copy the parent's background-image
           (the tab icon), duplicating it into this small flap shape. */
        background-color:inherit;
        z-index:-1;
    }
    /* The downward tail only marks the active page -- hidden by default
       (content:none suppresses the pseudo-element entirely) and only given
       real content/shape on the [aria-selected="true"] tab below. */
    div[role="tablist"] button[data-baseweb="tab"]::after {
        content:none;
    }
    div[role="tablist"] button[data-baseweb="tab"][aria-selected="true"]::after {
        content:"";
        position:absolute;
        left:50%;
        bottom:-16px;
        width:30px;
        height:30px;
        border-right:1px solid #1d4ed8;
        border-bottom:1px solid #1d4ed8;
        background-color:inherit;
        transform:translateX(-50%) rotate(45deg);
        border-radius:0 0 4px 0;
        z-index:-1;
    }
    /* The icon is a CSS background-image on the button itself (set per-tab
       via nth-child further down), not an <img> inside the label text --
       embedding it in the label broke programmatic tab switching (see the
       TAB_LABELS comment). The label text alone sits in this <p>, in the
       space to the right of the icon reserved by the button's padding. */
    div[role="tablist"] button[data-baseweb="tab"] p {
        display:flex !important;
        align-items:center !important;
        justify-content:center !important;
        margin:0 !important;
        color:inherit !important;
        font-weight:inherit !important;
        font-size:inherit !important;
        line-height:1.2;
        text-align:center;
        white-space:nowrap;
    }
    /* Active tab is highlighted in place -- border/background/back-sheet
       color change only, no vertical movement (no translateY). The back
       "sheet" (the offset box-shadow simulating a second folder layer)
       turns solid blue, which is the "back folder gets blue" look. */
    div[role="tablist"] button[data-baseweb="tab"][aria-selected="true"] {
        background-color:#eaf2ff !important;
        border-color:#2563eb !important;
        border-width:2px !important;
        color:#2563eb !important;
        box-shadow:
            0 4px 10px rgba(37,99,235,.15),
            -8px -8px 0 0 #2563eb !important;
        z-index:5 !important;
    }
    div[role="tablist"] button[data-baseweb="tab"][aria-selected="true"]::before,
    div[role="tablist"] button[data-baseweb="tab"][aria-selected="true"]::after {
        border-color:#2563eb !important;
    }
    div[role="tablist"] button[data-baseweb="tab"]:not([aria-selected="true"]):hover {
        background-color:#e2e8f0 !important;
        color:#334155 !important;
        transform:translateY(-3px);
        z-index:2;
    }
    div[role="tablist"] button[data-baseweb="tab"]:focus-visible {
        outline:3px solid rgba(37,99,235,.3);
        outline-offset:4px;
    }
    [data-testid="stTabs"] [data-baseweb="tab-highlight"] {display:none !important;}
    [data-testid="stTabs"] [data-baseweb="tab-border"] {display:none !important;}
    [data-baseweb="checkbox"] svg {fill:#ffffff!important;color:#ffffff!important;}
    [data-baseweb="checkbox"] div[aria-checked="true"],
    [data-baseweb="checkbox"] [aria-checked="true"] {background-color:var(--accent)!important;border-color:var(--accent)!important;}
    [data-testid="stAlert"] a, a {color:var(--accent)!important;}
    input:focus, textarea:focus, [data-baseweb="select"] > div:focus-within {border-color:var(--accent)!important;box-shadow:0 0 0 1px var(--accent)!important;}
    .resume-status-inline {color:#0f7a3d;font-weight:800;font-size:.92rem;}

    /* Compact Indeed-style unified search shell. Inputs remain the original
       v9.6 widgets so location and salary behavior are untouched. */
    .st-key-indeed_search_shell {
        border:1px solid #b8c8ea !important;
        border-radius:14px !important;
        background:#ffffff !important;
        padding:6px 8px !important;
        box-shadow:0 3px 12px rgba(16,42,92,.07);
        margin-bottom:10px;
    }
    .st-key-indeed_search_shell [data-testid="stHorizontalBlock"] {gap:0 !important;align-items:center !important;}
    .st-key-indeed_search_shell [data-testid="stTextInput"] {margin:0 !important;}
    .st-key-indeed_search_shell [data-testid="stTextInput"] > div {margin:0 !important;}
    .st-key-indeed_search_shell [data-testid="stTextInput"] input {
        background:transparent !important;
        border:0 !important;
        box-shadow:none !important;
        min-height:42px !important;
        height:42px !important;
        padding:0 14px !important;
        border-radius:0 !important;
        font-size:.95rem !important;
    }
    .st-key-indeed_search_shell [data-testid="column"]:nth-child(2) {border-left:1px solid #d9dee8;}
    .st-key-indeed_search_shell [data-testid="stButton"] button {
        min-height:42px !important;height:42px !important;border-radius:10px !important;
        background:#2557d6 !important;border-color:#2557d6 !important;color:#fff !important;
    }
    .st-key-search_filter_row [data-testid="stHorizontalBlock"] {gap:10px !important;align-items:center !important;}
    .st-key-search_filter_row [data-testid="stPopover"] button,
    .st-key-search_filter_row [data-testid="stSelectbox"] > div > div {
        min-height:40px !important;height:40px !important;border-radius:999px !important;
        background:#fff !important;border:1px solid #c9d6ee !important;box-shadow:none !important;
    }

    /* One real table: white rows, blue header, visible grid, green salary pills. */
    .jobs-table-wrap {border:1px solid #bfd0ee;border-radius:12px;overflow:hidden;background:#fff;}
    .jobs-table {width:100%;border-collapse:collapse;table-layout:fixed;background:#fff;}
    .jobs-table th {background:#eaf1ff;color:#123f91;text-transform:uppercase;letter-spacing:.035em;
        font-size:.72rem;font-weight:800;text-align:left;padding:12px 12px;border-right:1px solid #cbd8ee;border-bottom:1px solid #b9cbea;}
    .jobs-table th:last-child,.jobs-table td:last-child {border-right:0;}
    .jobs-table td {background:#fff;color:#162033;font-size:.86rem;line-height:1.3;padding:13px 12px;
        border-right:1px solid #dbe3f0;border-bottom:1px solid #dbe3f0;vertical-align:middle;word-wrap:break-word;}
    .jobs-table tr:last-child td {border-bottom:0;}
    .jobs-table tbody tr:hover td {background:#f7faff;}
    .jobs-table a.job-title-link {color:#0645ad !important;font-weight:700;text-decoration:none;}
    .jobs-table a.job-title-link:hover {text-decoration:underline;color:#2557d6 !important;}
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------- deterministic helpers ----------

def _posted_age_days(value: Any) -> int | None:
    if value is None or not str(value).strip():
        return None
    text = str(value).strip()
    if re.search(r"30\+\s*days?", text, re.I):
        return 30
    match = re.search(r"(?:posted\s+)?(\d+)\s+days?\s+ago", text, re.I)
    if match:
        return int(match.group(1))
    if re.search(r"posted\s+today|^today$", text, re.I):
        return 0
    if re.search(r"posted\s+yesterday|^yesterday$", text, re.I):
        return 1
    parsed = pd.to_datetime(value, errors="coerce", utc=True)
    if pd.isna(parsed):
        return None
    return max(0, int((pd.Timestamp.now(tz="UTC").normalize() - parsed.normalize()).days))


def _friendly_posted(value: Any) -> str:
    days = _posted_age_days(value)
    if days is None:
        return "Unknown"
    if days == 0:
        return "Today"
    if days == 1:
        return "1 day ago"
    if days >= 30:
        return "30+ days ago"
    return f"{days} days ago"


def _passes_date_filter(job: dict, choice: str) -> bool:
    if choice == "Any time":
        return True
    days = _posted_age_days(job.get("date_posted") or job.get("posted_date") or job.get("created"))
    if days is None:
        return False
    limits = {"Last 24 hours": 1, "Last 3 days": 3, "Last 7 days": 7, "Last 14 days": 14, "Last 30 days": 30}
    return days <= limits[choice]


def _job_text(job: dict) -> str:
    return " ".join(str(job.get(k, "") or "") for k in ("title", "company", "location", "description")).lower()


def _work_arrangement(job: dict) -> str:
    text = _job_text(job)
    if "hybrid" in text:
        return "Hybrid"
    if "remote" in text or "work from home" in text:
        return "Remote"
    return "On-site"


def _display_location(job: dict) -> str:
    """Location text for display, preferring "Remote" over a structured
    location field that can be wrong specifically for remote roles.

    Confirmed concretely: an Adzuna posting explicitly titled and described
    as fully remote came through geocoded as "San Jose, Santa Clara
    County" -- almost certainly the employer's registered address, not
    where the role is actually based. _work_arrangement already detects
    "remote" from the posting's own text; this reuses that signal instead
    of trusting the structured field at face value.
    """
    if _work_arrangement(job) == "Remote":
        return "Remote"
    return str(job.get("location", "") or "")


def _employment_type(job: dict) -> str:
    text = _job_text(job)
    if "internship" in text or re.search(r"\bintern\b", text):
        return "Internship"
    if "part-time" in text or "part time" in text:
        return "Part-time"
    if "temporary" in text or "temp position" in text:
        return "Temporary"
    if "contract" in text or "contractor" in text:
        return "Contract"
    return "Full-time"



SALARY_CACHE_VERSION = 3
SALARY_CACHE_TTL_SECONDS = 30 * 24 * 60 * 60
SALARY_CACHE_PATH = Path(__file__).with_name("salary_enrichment_cache.json")


class _VisibleTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._hidden_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in {"script", "style", "noscript", "svg"}:
            self._hidden_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style", "noscript", "svg"} and self._hidden_depth:
            self._hidden_depth -= 1

    def handle_data(self, data: str) -> None:
        if not self._hidden_depth and data.strip():
            self.parts.append(data.strip())


def _html_visible_text(raw_html: str) -> str:
    parser = _VisibleTextParser()
    try:
        parser.feed(raw_html)
    except Exception:
        pass
    return html.unescape(" ".join(parser.parts))


def _load_salary_cache() -> dict[str, dict[str, Any]]:
    try:
        payload = json.loads(SALARY_CACHE_PATH.read_text(encoding="utf-8"))
        if payload.get("version") != SALARY_CACHE_VERSION:
            return {}
        now = time.time()
        return {
            str(k): v for k, v in payload.get("items", {}).items()
            if now - float(v.get("saved_at", 0)) < SALARY_CACHE_TTL_SECONDS
        }
    except Exception:
        return {}


def _save_salary_cache(items: dict[str, dict[str, Any]]) -> None:
    try:
        temp = SALARY_CACHE_PATH.with_suffix(".tmp")
        temp.write_text(json.dumps({"version": SALARY_CACHE_VERSION, "items": items}, ensure_ascii=False), encoding="utf-8")
        temp.replace(SALARY_CACHE_PATH)
    except Exception:
        pass


def _salary_cache_key(job: dict) -> str:
    raw = str(job.get("apply_link") or job.get("job_url") or job.get("url") or job.get("job_id") or "").strip()
    return hashlib.sha256(raw.encode("utf-8", errors="ignore")).hexdigest() if raw else ""


@st.cache_data(ttl=SALARY_CACHE_TTL_SECONDS, show_spinner=False)
def _fetch_job_detail_html(url: str) -> str:
    if not url or not url.lower().startswith(("http://", "https://")):
        return ""
    try:
        response = requests.get(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
                "Accept-Language": "en-US,en;q=0.9",
            },
            timeout=10,
            allow_redirects=True,
        )
        response.raise_for_status()
        return response.text[:3_000_000]
    except Exception:
        return ""


def _jsonld_salary_ranges(raw_html: str) -> list[tuple[float, float, str | None, bool]]:
    ranges: list[tuple[float, float, str | None, bool]] = []
    scripts = re.findall(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        raw_html,
        flags=re.I | re.S,
    )

    def number(value: Any) -> float | None:
        if value is None:
            return None
        match = re.search(r"[\d,.]+", str(value))
        return float(match.group(0).replace(",", "")) if match else None

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            base = node.get("baseSalary")
            if isinstance(base, dict):
                value = base.get("value", base)
                if isinstance(value, dict):
                    lo = number(value.get("minValue") or value.get("value"))
                    hi = number(value.get("maxValue") or value.get("value"))
                    unit = str(value.get("unitText") or base.get("unitText") or "").lower()
                    if lo is not None and hi is not None:
                        is_hourly = "hour" in unit or (lo < 1000 and hi < 1000)
                        ranges.append((min(lo, hi), max(lo, hi), None, is_hourly))
            for child in node.values():
                walk(child)
        elif isinstance(node, list):
            for child in node:
                walk(child)

    for script in scripts:
        try:
            walk(json.loads(html.unescape(script.strip())))
        except Exception:
            continue
    return ranges


def _enrich_job_salary(job: dict, force: bool = False) -> dict:
    """Fetch a missing salary once, cache it, and return an enriched copy."""
    enriched = dict(job)
    if not force and _salary_ranges(enriched):
        return enriched
    key = _salary_cache_key(enriched)
    if not key:
        return enriched
    cache = _load_salary_cache()
    cached = cache.get(key)
    if cached:
        enriched["salary_enriched_ranges"] = cached.get("ranges", [])
        return enriched

    url = str(enriched.get("apply_link") or enriched.get("job_url") or enriched.get("url") or "")
    raw_html = _fetch_job_detail_html(url)
    if not raw_html:
        return enriched

    detail_text = _html_visible_text(raw_html)
    probe = dict(enriched)
    probe["salary_detail_text"] = detail_text
    parsed = _jsonld_salary_ranges(raw_html)
    parsed.extend(_salary_ranges(probe, _skip_enriched=True))

    unique: list[tuple[float, float, str | None, bool]] = []
    seen: set[tuple[int, int, str]] = set()
    for lo, hi, label, is_hourly in parsed:
        item = (round(float(lo)), round(float(hi)), str(label or "").lower())
        if item not in seen:
            seen.add(item)
            unique.append((float(lo), float(hi), label, is_hourly))
    if unique:
        serialized = [[lo, hi, label, is_hourly] for lo, hi, label, is_hourly in unique]
        enriched["salary_enriched_ranges"] = serialized
        cache[key] = {"saved_at": time.time(), "ranges": serialized, "url": url}
        _save_salary_cache(cache)
    return enriched


def _salary_ranges(job: dict, _skip_enriched: bool = False) -> list[tuple[float, float, str | None, bool]]:
    """Return every explicit salary range found in structured fields or posting text.

    Each item is (low, high, label, is_hourly). Hourly-looking figures are
    kept in their native per-hour units (not converted to an annualized
    estimate) so they can be displayed as an actual hourly rate -- callers
    that need an annual-equivalent number for filtering/sorting should
    convert explicitly (see _salary_numbers).
    """
    def number(value: Any) -> float | None:
        if value in (None, ""):
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            # Require at least one digit so a stray "." or "," alone (seen in
            # some connector-scraped text) doesn't reach float() and crash.
            match = re.search(r"(\d[\d,]*\.?\d*)", str(value))
            if not match:
                return None
            try:
                return float(match.group(1).replace(",", ""))
            except ValueError:
                return None

    ranges: list[tuple[float, float, str | None, bool]] = []
    if not _skip_enriched:
        for item in job.get("salary_enriched_ranges", []) or []:
            try:
                lo, hi = float(item[0]), float(item[1])
                label = item[2] if len(item) > 2 else None
                is_hourly = bool(item[3]) if len(item) > 3 else False
                ranges.append((lo, hi, label, is_hourly))
            except (TypeError, ValueError, IndexError):
                continue
        if ranges:
            return ranges

    low = number(job.get("salary_min"))
    high = number(job.get("salary_max"))

    if low is not None or high is not None:
        lo = low if low is not None else high
        hi = high if high is not None else low
        if lo is not None and hi is not None:
            # Clearly small structured values are a per-hour rate, not an
            # annual salary -- kept as-is rather than annualized.
            is_hourly = lo < 1000 and hi < 1000
            # Same sanity bounds as the text parser below: Adzuna sometimes
            # reports a stray figure (e.g. 6000 -- a monthly amount or a
            # stipend) that is neither a real hourly rate nor an annual
            # salary. Ignore it and fall back to the posting text.
            plausible = (5 <= hi <= 500) if is_hourly else hi >= 20_000
            if plausible:
                ranges.append((lo, hi, None, is_hourly))
                return ranges

    text = " ".join(
        str(job.get(k, "") or "")
        for k in ("description", "summary", "salary", "compensation", "salary_detail_text")
    )

    # Handles examples such as:
    # $120,000 - $175,000 per year
    # 124,000 USD - 195,500 USD for Level 3
    # 152,000 USD–230,000 USD for Level 4
    range_pattern = re.compile(
        r"(?:USD\s*|\$\s*)?([\d,.]+)\s*(?:USD)?\s*"
        r"(?:-|–|—|to)\s*(?:USD\s*|\$\s*)?([\d,.]+)\s*(?:USD)?"
        r"(?:\s*(?:/|per\s+)?(hour|hr|year|yr|annum|annual))?"
        r"(?:\s*(?:for\s+)?(Level\s*\d+|L\d+))?",
        flags=re.IGNORECASE,
    )

    for match in range_pattern.finditer(text):
        lo = number(match.group(1))
        hi = number(match.group(2))
        if lo is None or hi is None:
            continue

        unit = (match.group(3) or "").lower()
        label = match.group(4)
        is_hourly = unit in {"hour", "hr"} or (lo < 1000 and hi < 1000)

        if is_hourly:
            # Sanity bound for a real hourly rate; rejects unrelated small
            # numbers (e.g. dates, IDs) the greedy regex might match.
            if hi < 5 or hi > 500:
                continue
        else:
            # Avoid treating dates, IDs, and tiny unrelated number spans as salary.
            if hi < 20_000:
                continue
        if lo > hi:
            lo, hi = hi, lo
        ranges.append((lo, hi, label, is_hourly))

    # Remove duplicate ranges while preserving posting order.
    unique: list[tuple[float, float, str | None, bool]] = []
    seen: set[tuple[int, int, str]] = set()
    for lo, hi, label, is_hourly in ranges:
        key = (round(lo), round(hi), (label or "").lower())
        if key not in seen:
            seen.add(key)
            unique.append((lo, hi, label, is_hourly))
    return unique


def _salary_numbers(job: dict) -> tuple[float | None, float | None]:
    """Annual-equivalent (low, high) across all ranges, for filtering/sorting.

    Hourly ranges are converted to an annualized estimate here only -- this
    is not shown to the user, who always sees the native hourly rate.
    """
    ranges = _salary_ranges(job)
    if not ranges:
        return None, None
    los = [lo * 2080 if is_hourly else lo for lo, hi, _label, is_hourly in ranges]
    his = [hi * 2080 if is_hourly else hi for lo, hi, _label, is_hourly in ranges]
    return min(los), max(his)


def _salary_label(job: dict) -> str:
    """Full salary label for the detail panel.

    Annual figures are rounded to the nearest $1,000 with a "K" suffix,
    collapsing to a single number when low and high round to the same
    thousand (most postings list one figure, not a real range) instead of
    showing e.g. "$120K - $120K". Hourly-rate postings show the exact
    per-hour figures instead -- never converted to an annualized estimate.
    """
    ranges = _salary_ranges(job)
    if not ranges:
        return "Not listed"

    def to_k(value: float) -> str:
        return f"${round(value / 1000):,}K"

    parts = []
    for low, high, level, is_hourly in ranges:
        if is_hourly:
            text = (
                f"${low:,.2f}/hr"
                if round(low, 2) == round(high, 2)
                else f"${low:,.2f} – ${high:,.2f}/hr"
            )
        else:
            text = to_k(low) if round(low / 1000) == round(high / 1000) else f"{to_k(low)} – {to_k(high)}"
        if level:
            text += f" ({level.title().replace('L', 'L')})"
        parts.append(text)

    # Preserve complete multi-level compensation while keeping ordinary rows compact.
    return "; ".join(parts)


def _salary_label_table(job: dict) -> str:
    """Compact salary label for the results table.

    Shows only the minimum, with a "+" suffix when there's a real range
    (e.g. "$120K+" instead of "$120K - $160K"). Hourly-rate postings show
    the per-hour minimum with a "/h" suffix (e.g. "$25+/h") instead of an
    annualized figure.
    """
    ranges = _salary_ranges(job)
    if not ranges:
        return "Not listed"
    low, high, _level, is_hourly = ranges[0]

    if is_hourly:
        base = f"${round(low):,}"
        has_range = round(low) != round(high)
        suffix = "/h"
    else:
        base = f"${round(low / 1000):,}K"
        has_range = round(low / 1000) != round(high / 1000)
        suffix = ""

    return f"{base}+{suffix}" if has_range else f"{base}{suffix}"


def _matches_level(title: str, levels: list[str]) -> bool:
    if not levels:
        return True
    t = str(title or "").lower()
    detected = "Engineer"
    if re.search(r"\bprincipal\b", t): detected = "Principal Engineer"
    elif re.search(r"\bstaff\b", t): detected = "Staff Engineer"
    elif re.search(r"\bsenior\b|\bsr\.?\b", t): detected = "Senior Engineer"
    elif re.search(r"\bdirector\b", t): detected = "Director"
    elif re.search(r"\bmanager\b", t): detected = "Manager"
    return detected in levels


def _filter_jobs(jobs: list[dict], date_choice: str, levels: list[str], salary_floor: int,
                 arrangements: list[str], employment_types: list[str]) -> list[dict]:
    filtered = []
    for job in jobs:
        if not _passes_date_filter(job, date_choice):
            continue
        if not _matches_level(job.get("title", ""), levels):
            continue
        arrangement = _work_arrangement(job)
        employment = _employment_type(job)
        if arrangements and arrangement not in arrangements:
            continue
        if employment_types and employment not in employment_types:
            continue
        low, high = _salary_numbers(job)
        if salary_floor and (high or low or 0) < salary_floor:
            continue
        job = dict(job)
        job["work_arrangement"] = arrangement
        job["employment_type"] = employment
        filtered.append(job)
    return filtered


def _job_search_text(job: dict) -> str:
    """Text used for transparent, deterministic keyword matching."""
    fields = [
        job.get("title", ""),
        job.get("description", ""),
        job.get("summary", ""),
        job.get("company", ""),
        job.get("location", ""),
        job.get("query", ""),
    ]
    return re.sub(r"\s+", " ", " ".join(str(value or "") for value in fields).lower())


def _keyword_in_text(key_l: str, text: str) -> bool:
    """Word-boundary match instead of plain substring.

    A plain `in` check made "scan" match "CT Scanning", "3D Scanning", etc --
    common English words used as DFT/test keywords (scan, test, sort) hit
    unrelated postings (medical imaging, retail, generic data engineering)
    just as strongly as a real semiconductor scan-chain/ATPG posting, which
    was drowning out genuinely relevant results in the keyword-sorted table.
    """
    return re.search(rf"\b{re.escape(key_l)}\b", text) is not None


# Reverse lookup built once from CAREER_PATHS: which role categories a given
# suggested keyword belongs to. Every keyword offered in the résumé-suggestion
# checkboxes is a literal CAREER_PATHS term (see _suggest_from_resume), so
# this covers every keyword the UI actually lets a user select.
_KEYWORD_CATEGORY_MAP: dict[str, set[str]] = {}
for _category, _terms in CAREER_PATHS.items():
    for _term in _terms:
        _KEYWORD_CATEGORY_MAP.setdefault(_term.lower(), set()).add(_category)


def _category_cooccurrence_bonus(matched_keywords: list[str]) -> int:
    """Reward postings that match several keywords from the *same* role
    category over ones matching only one, generic, isolated term.

    A real DFT posting tends to match several category terms together
    ("scan" + "ATPG" + "wafer sort"); an unrelated posting that only shares
    one common word with the category ("scan" alone, from a grocery-store or
    hospital listing) does not. This works for whatever CAREER_PATHS is
    configured with -- it carries no hardcoded company or industry name, so
    it holds up if this app is ever pointed at a different job vertical.
    """
    category_counts: dict[str, int] = {}
    for keyword in matched_keywords:
        for category in _KEYWORD_CATEGORY_MAP.get(keyword.lower(), ()):
            category_counts[category] = category_counts.get(category, 0) + 1
    return sum(2 * (count - 1) for count in category_counts.values() if count >= 2)


def _keyword_match_details(job: dict, selected_keywords: list[str]) -> tuple[int, list[str]]:
    """Return a deterministic score and the exact approved keywords matched.

    A title match is worth 3 points and a description/other-text match is
    worth 1 point. There is no résumé similarity score and no AI ranking.

    This score stays keyword-relevance-only -- same-category co-occurrence,
    Adzuna category relevance, and preferred-company boost are each their own
    sort-priority level below this one (see _sort_jobs), not summed into a
    single number. Summing them would let a big co-occurrence or company
    bonus silently outrank a stronger keyword match, exactly the kind of
    "weak Intel posting outranks a strong small-company match" outcome the
    priority ordering is meant to prevent.
    """
    title = str(job.get("title", "") or "").lower()
    full_text = _job_search_text(job)
    score = 0
    matched: list[str] = []
    for keyword in selected_keywords:
        key = str(keyword or "").strip()
        if not key:
            continue
        key_l = key.lower()
        if _keyword_in_text(key_l, title):
            score += 3
            matched.append(key)
        elif _keyword_in_text(key_l, full_text):
            score += 1
            matched.append(key)
    return score, matched


# Words that appear in almost every engineering title, so sharing one of them
# says nothing about whether a posting fits the search ("Mechanical Engineer"
# shares "engineer" with "product engineer" but is not a product-engineering
# job).
_GENERIC_TITLE_WORDS = {
    "engineer", "engineers", "engineering", "senior", "sr", "staff", "principal", "lead",
    "manager", "director", "intern", "internship", "junior", "jr", "associate", "specialist",
    "technician", "new", "college", "grad", "graduate", "and", "of", "the", "for", "in", "to",
    "development", "system", "systems", "post", "field", "i", "ii", "iii", "iv", "1", "2", "3",
}


def _title_relevance_terms(search_terms: str, selected_paths: list[str], selected_keywords: list[str]) -> list[str]:
    """Distinctive words/phrases a relevant job title should contain.

    Built only from what the user chose -- the typed search, the role
    categories' own queries, and approved keywords -- with generic title
    words removed, so it stays deterministic and explainable.
    """
    terms: list[str] = []
    # The typed search and role-category queries are split into their
    # distinctive words ("failure analysis engineer" -> "failure", "analysis").
    for phrase in [search_terms] + build_queries(selected_paths, [], False):
        for word in re.findall(r"[a-z0-9+#/.-]+", str(phrase or "").lower()):
            word = word.strip(".-/")
            if word and word not in _GENERIC_TITLE_WORDS:
                terms.append(word)
    # Approved keywords stay whole: "data analysis" should not let every
    # "Data Engineer" through on the word "data" alone.
    for keyword in selected_keywords:
        keyword_l = str(keyword or "").strip().lower()
        if keyword_l and keyword_l not in _GENERIC_TITLE_WORDS:
            terms.append(keyword_l)
    return list(dict.fromkeys(terms))


# Established job titles that contain a search word but mean something else
# entirely (a "Site Reliability Engineer" is a software-operations role, not
# reliability/qualification engineering). Removed from a title before scoring.
_TITLE_FALSE_FRIENDS = ["site reliability"]


def _title_relevance_matches(title: str, terms: list[str]) -> list[str]:
    title_l = str(title or "").lower()
    for phrase in _TITLE_FALSE_FRIENDS:
        title_l = title_l.replace(phrase, " ")
    matches = [term for term in terms if _keyword_in_text(term, title_l)]
    # Count "failure analysis" once, not again as "failure" and "analysis".
    return [
        term for term in matches
        if not any(term != other and _keyword_in_text(term, other) for other in matches)
    ]


def _title_relevance_score(title: str, terms: list[str]) -> int:
    return len(_title_relevance_matches(title, terms))


def _match_reason(row: pd.Series) -> str:
    """One-line, human-readable explanation of a row's match score."""
    searched = list(row.get("search_terms_hit") or [])
    title_terms = [t for t in (row.get("title_terms") or []) if t not in searched]
    keywords = row.get("matched_keywords")
    keywords = list(keywords) if isinstance(keywords, (list, tuple)) else []
    title_l = str(row.get("title", "") or "").lower()
    title_keywords = [k for k in keywords if _keyword_in_text(k.lower(), title_l)]
    text_keywords = [k for k in keywords if k not in title_keywords]
    in_title = list(dict.fromkeys(title_terms + title_keywords))
    parts = []
    if searched:
        parts.append("Your search: " + ", ".join(searched))
    if in_title:
        parts.append("Title: " + ", ".join(in_title[:5]))
    if text_keywords:
        parts.append("Posting: " + ", ".join(text_keywords[:5]))
    return " · ".join(parts) or "No search terms matched"


def _keyword_match_breakdown(job: dict, selected_keywords: list[str]) -> tuple[list[str], list[str], list[str]]:
    """Return title matches, body matches, and approved keywords not found."""
    title = str(job.get("title", "") or "").lower()
    full_text = _job_search_text(job)
    title_hits, body_hits, missing = [], [], []
    for keyword in selected_keywords:
        key = str(keyword or "").strip()
        if not key:
            continue
        key_l = key.lower()
        if _keyword_in_text(key_l, title):
            title_hits.append(key)
        elif _keyword_in_text(key_l, full_text):
            body_hits.append(key)
        else:
            missing.append(key)
    return title_hits, body_hits, missing


def _smart_job_summary(job: dict, matched_keywords: list[str]) -> str:
    """Create a short synthesized summary without reproducing posting sentences."""
    title = str(job.get("title", "") or "").lower()
    text = _job_search_text(job)
    themes = []
    theme_rules = [
        ("design-for-test and production test", ["dft", "atpg", "scan", "mbist", "jtag", "test engineer"]),
        ("product development and silicon bring-up", ["product development", "bring-up", "silicon validation", "post-silicon"]),
        ("yield improvement and manufacturing readiness", ["yield", "manufacturing", "npi", "production"]),
        ("failure analysis and root-cause investigation", ["failure analysis", "root cause", "debug", "fa "]),
        ("validation and verification", ["validation", "verification", "characterization"]),
        ("data-driven engineering analysis", ["data analysis", "jmp", "sql", "python", "analytics"]),
    ]
    for label, needles in theme_rules:
        if any(n in text for n in needles):
            themes.append(label)
    themes = themes[:3]
    if not themes:
        themes = ["core engineering execution and cross-functional product support"]
    level = "senior-level " if any(x in title for x in ["senior", "sr.", "staff", "principal"]) else ""
    fit = ", ".join(matched_keywords[:4]) if matched_keywords else "the selected role category"
    return (
        f"A {level}role centered on {', '.join(themes)}. "
        f"It appears most relevant because the posting aligns with {fit}."
    )

_PREFERRED_COMPANY_BOOST = 10


def _company_boost(company: str, preferred_companies: list[str]) -> int:
    """Flat tiebreaker bonus when `company` is one the user has explicitly
    selected in the Companies filter -- not a permanently hardcoded weight
    table. "Preferred companies" means whatever the user picked, so this
    generalizes to any vertical (a hospital, a university, a startup list)
    instead of being tied to semiconductor names specifically.
    """
    name = str(company or "").strip().lower()
    if not name:
        return 0
    for preferred in preferred_companies:
        preferred_l = str(preferred or "").strip().lower()
        if preferred_l and (preferred_l in name or name in preferred_l):
            return _PREFERRED_COMPANY_BOOST
    return 0


def _category_penalty(category: str) -> int:
    """Down-weight (never hide) postings from an Adzuna industry category
    unrelated to engineering (config.ADZUNA_LOW_RELEVANCE_CATEGORIES).

    Only Adzuna postings carry a category at all; connector postings pass an
    empty string here and are never penalized.
    """
    return -6 if str(category or "").strip().lower() in ADZUNA_LOW_RELEVANCE_CATEGORIES else 0


def _sort_jobs(df: pd.DataFrame, selected_keywords: list[str] | None = None,
               relevance_terms: list[str] | None = None, search_terms: str = "") -> pd.DataFrame:
    """Sort by a strict priority ladder, each level only breaking ties left
    by the level above it -- never summed into one score, so a lower level
    (e.g. preferred-company boost) can never outrank a stronger result on a
    higher level (e.g. keyword relevance):

    1. Match score = approved-keyword points (3 per title match, 1 per
       posting-text match) + 2 per distinctive search/role-category term in
       the title (see _title_relevance_terms) + 2 more per word typed in the
       search box that the title contains, so what you typed outranks the
       broader role categories. Shown in the results table with the terms
       behind it, so the order is explainable row by row.
    2. Same-category keyword co-occurrence
    3. (career level / location / salary / date already applied as hard
       filters before this function ever runs -- see _filter_jobs and
       _location_matches -- so they've already taken priority over sorting)
    4. Adzuna category relevance
    5. Preferred-company boost, only if the user has that toggle enabled
    6. Posting freshness, then title, as final deterministic tiebreakers
    """
    if df.empty:
        return df
    work = df.copy()
    selected_keywords = selected_keywords or []
    source_dates = work.get("date_posted", work.get("posted_date", work.get("created", "")))
    work["_age"] = pd.Series(source_dates, index=work.index).apply(_posted_age_days).fillna(99999)
    work["_title"] = work.get("title", "").astype(str).str.lower()

    if selected_keywords:
        details = work.apply(lambda row: _keyword_match_details(row.to_dict(), selected_keywords), axis=1)
        work["keyword_match_score"] = details.apply(lambda item: item[0])
        work["matched_keywords"] = details.apply(lambda item: item[1])
    else:
        work["keyword_match_score"] = 0
        work["matched_keywords"] = [[] for _ in range(len(work))]

    relevance_terms = relevance_terms or []
    typed_terms = _title_relevance_terms(search_terms, [], [])
    work["title_terms"] = work["_title"].apply(lambda title: _title_relevance_matches(title, relevance_terms))
    work["search_terms_hit"] = work["_title"].apply(lambda title: _title_relevance_matches(title, typed_terms))
    work["match_score"] = (
        work["keyword_match_score"]
        + 2 * work["title_terms"].apply(len)
        + 2 * work["search_terms_hit"].apply(len)
    )
    work["match_reason"] = work.apply(_match_reason, axis=1)
    work["_cooccurrence"] = work["matched_keywords"].apply(_category_cooccurrence_bonus)

    # Wrapped in pd.Series explicitly (not just .astype on the .get result)
    # because "category" may be entirely absent from the frame -- a
    # connector-only search never calls normalize_adzuna_job at all, so the
    # column wouldn't exist yet and .get's default ("") would be a bare str,
    # which has no .astype method.
    work["_category_relevance"] = pd.Series(work.get("category", ""), index=work.index).astype(str).apply(_category_penalty)

    if st.session_state.get("prioritize_preferred_companies", True):
        preferred_companies = st.session_state.get("companies", [])
        work["_company_boost"] = pd.Series(work.get("company", ""), index=work.index).astype(str).apply(
            lambda c: _company_boost(c, preferred_companies)
        )
    else:
        work["_company_boost"] = 0

    return work.sort_values(
        ["match_score", "keyword_match_score", "_cooccurrence", "_category_relevance", "_company_boost", "_age", "_title"],
        ascending=[False, False, False, False, False, True, True],
        kind="stable",
    ).drop(columns=["_age", "_title", "_cooccurrence", "_category_relevance", "_company_boost"])


# Coordinates for common semiconductor-industry hub cities, so ordinary
# searches resolve instantly and never depend on a live geocoding call.
# Nominatim (below) is used only as a fallback for locations not listed here.
_KNOWN_CITY_COORDS: dict[str, tuple[float, float]] = {
    "san jose, ca": (37.3382, -121.8863),
    "santa clara, ca": (37.3541, -121.9552),
    "sunnyvale, ca": (37.3688, -122.0363),
    "milpitas, ca": (37.4323, -121.8996),
    "fremont, ca": (37.5483, -121.9886),
    "cupertino, ca": (37.3230, -122.0322),
    "palo alto, ca": (37.4419, -122.1430),
    "mountain view, ca": (37.3861, -122.0839),
    "san francisco, ca": (37.7749, -122.4194),
    "folsom, ca": (38.6779, -121.1761),
    "sacramento, ca": (38.5816, -121.4944),
    "san diego, ca": (32.7157, -117.1611),
    "austin, tx": (30.2672, -97.7431),
    "dallas, tx": (32.7767, -96.7970),
    "richardson, tx": (32.9483, -96.7299),
    "chandler, az": (33.3062, -111.8413),
    "phoenix, az": (33.4484, -112.0740),
    "tempe, az": (33.4255, -111.9400),
    "hillsboro, or": (45.5229, -122.9898),
    "portland, or": (45.5152, -122.6784),
    "beaverton, or": (45.4871, -122.8037),
    "boise, id": (43.6150, -116.2023),
    "albany, ny": (42.6526, -73.7562),
    "malta, ny": (43.0086, -73.7893),
    "colorado springs, co": (38.8339, -104.8214),
    "fort collins, co": (40.5853, -105.0844),
    "allentown, pa": (40.6084, -75.4902),
    # Wider San Francisco Bay Area coverage. Real scraped postings (company
    # connectors, not Adzuna's already-geocoded results) frequently list
    # suburb/county-level locations that fall outside the core hub-city list
    # above -- each one not covered here falls back to a live, throttled
    # (~1 req/sec) geocode call, which is the main cost of a search with
    # many distinct locations. This list trades a bit of file size for
    # meaningfully fewer of those live calls.
    "san mateo, ca": (37.5630, -122.3255),
    "redwood city, ca": (37.4852, -122.2364),
    "menlo park, ca": (37.4530, -122.1817),
    "belmont, ca": (37.5202, -122.2758),
    "san carlos, ca": (37.5072, -122.2605),
    "burlingame, ca": (37.5779, -122.3483),
    "foster city, ca": (37.5585, -122.2711),
    "south san francisco, ca": (37.6547, -122.4077),
    "daly city, ca": (37.6879, -122.4702),
    "oakland, ca": (37.8044, -122.2712),
    "berkeley, ca": (37.8715, -122.2730),
    "alameda, ca": (37.7652, -122.2416),
    "emeryville, ca": (37.8313, -122.2852),
    "hayward, ca": (37.6688, -122.0808),
    "san leandro, ca": (37.7249, -122.1561),
    "san lorenzo, ca": (37.6819, -122.1247),
    "union city, ca": (37.5934, -122.0439),
    "newark, ca": (37.5297, -122.0402),
    "pleasanton, ca": (37.6624, -121.8747),
    "dublin, ca": (37.7022, -121.9358),
    "san ramon, ca": (37.7799, -121.9780),
    "walnut creek, ca": (37.9101, -122.0652),
    "concord, ca": (37.9780, -122.0311),
    "livermore, ca": (37.6819, -121.7680),
    "gilroy, ca": (37.0058, -121.5683),
    "morgan hill, ca": (37.1305, -121.6544),
    "los gatos, ca": (37.2358, -121.9624),
    "saratoga, ca": (37.2638, -122.0230),
    "campbell, ca": (37.2872, -121.9500),
    "los altos, ca": (37.3852, -122.1141),
    "east palo alto, ca": (37.4688, -122.1411),
    "santa clara county, ca": (37.3541, -121.9552),
    "alameda county, ca": (37.6017, -121.7195),
    "san mateo county, ca": (37.4337, -122.4029),
    # Broader metro coverage — not semiconductor-specific, but common search targets.
    "los angeles, ca": (34.0522, -118.2437),
    "el segundo, ca": (33.9192, -118.4165),
    "torrance, ca": (33.8358, -118.3406),
    "long beach, ca": (33.7701, -118.1937),
    "irvine, ca": (33.6846, -117.8265),
    "santa monica, ca": (34.0195, -118.4912),
    "culver city, ca": (34.0211, -118.3965),
    "pasadena, ca": (34.1478, -118.1445),
    "san bernardino, ca": (34.1083, -117.2898),
    "orange county, ca": (33.7175, -117.8311),
    "new york, ny": (40.7128, -74.0060),
    "seattle, wa": (47.6062, -122.3321),
    "chicago, il": (41.8781, -87.6298),
    "boston, ma": (42.3601, -71.0589),
    "denver, co": (39.7392, -104.9903),
}

# Autocomplete suggestions for the location field -- "Remote" plus every
# known hub city, nicely-cased for display.
LOCATION_SUGGESTIONS: list[str] = ["Remote"] + sorted(
    f"{city.strip().title()}, {state.strip().upper()}"
    for key in _KNOWN_CITY_COORDS
    for city, state in [key.rsplit(", ", 1)]
)


def _static_coords(cleaned_value: str) -> tuple[float, float] | None:
    """Look up a cleaned 'City, ST' string against the known-hub table.

    Tries the full cleaned string first, then just the 'City, ST' portion
    (in case a ', USA' suffix or ZIP got appended), so it still hits for
    minor formatting differences without needing a network call.
    """
    key = cleaned_value.strip().lower()
    if key in _KNOWN_CITY_COORDS:
        return _KNOWN_CITY_COORDS[key]
    parts = [p.strip() for p in key.split(",")]
    if len(parts) >= 2:
        short_key = f"{parts[0]}, {parts[1]}"
        if short_key in _KNOWN_CITY_COORDS:
            return _KNOWN_CITY_COORDS[short_key]
    return None


def _clean_location_text(value: str) -> str:
    """Normalize provider location strings without changing what is displayed."""
    text = re.sub(r"[_|]+", " ", str(value or "")).strip()
    text = re.sub(r"\s+", " ", text)
    # Provider feeds sometimes use "US, CA, Santa Clara". Geocoders are more
    # reliable with the city first, while the original location stays untouched
    # in the table.
    match = re.match(r"^US\s*,\s*([A-Za-z]{2})\s*,\s*(.+)$", text, flags=re.I)
    if match:
        text = f"{match.group(2)}, {match.group(1)}, USA"
    return text


_last_geocode_call: list[float] = [0.0]

# Diagnostics for the live-geocode fallback -- reset at the start of each
# _search_jobs() call and read at the end, so a slow search can actually
# show *why* (e.g. "42 live geocode calls, 51.3s") instead of guessing.
# Cheap enough to always run; not gated behind a debug flag.
_geocode_diagnostics = {"live_calls": 0, "live_seconds": 0.0, "distinct_uncached": set()}


# Coordinates for a real place never change, so this is cached to disk (the
# same shared utils/fetch_cache.py used for job fetches) with a long TTL --
# a location resolved once stays resolved permanently across app restarts,
# instead of the in-memory st.cache_data this used before, which was being
# wiped by every single code reload during development (i.e. constantly),
# forcing the same cities to be re-geocoded from scratch on nearly every
# test. st.cache_data is kept as an outer layer too: free, no-disk-I/O
# repeat lookups within one running process.
_GEOCODE_CACHE_TTL_SECONDS = 90 * 24 * 60 * 60


@st.cache_data(ttl=86400, show_spinner=False)
def _geocode_location(value: str) -> tuple[float, float] | None:
    """Resolve a city/state/ZIP or provider location to coordinates.

    Checks the static hub-city table first (instant, no network call, can
    never be rate-limited), then the persistent disk cache, and only then
    falls back to the live Nominatim API -- throttled to stay under
    Nominatim's ~1 request/second usage limit so results don't silently
    disappear when several unique locations are geocoded in one search.
    """
    query = _clean_location_text(value)
    if not query or query.lower() == "remote":
        return None

    static_hit = _static_coords(query)
    if static_hit:
        return static_hit

    if re.fullmatch(r"\d{5}(?:-\d{4})?", query):
        query = f"{query}, USA"
    # Workday's "2 Locations" / "Multiple Locations" are counts, not places --
    # every live lookup for them failed, one second at a time, every search.
    if re.fullmatch(r"(\d+|multiple)\s+locations?", query, flags=re.I):
        return None

    cache_key = make_key("geocode", query)
    cached = cache_get(cache_key, ttl_seconds=_GEOCODE_CACHE_TTL_SECONDS)
    if cached is not None:
        return (float(cached[0]), float(cached[1])) if cached else None

    call_started = time.perf_counter()
    _geocode_diagnostics["distinct_uncached"].add(query.lower())

    # Throttle live lookups to respect Nominatim's rate limit.
    elapsed = time.monotonic() - _last_geocode_call[0]
    if elapsed < 1.05:
        time.sleep(1.05 - elapsed)
    _last_geocode_call[0] = time.monotonic()

    result: tuple[float, float] | None = None
    answered = False
    try:
        response = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": query, "format": "jsonv2", "limit": 1},
            headers={"User-Agent": "SemiconductorCareerAssistant/10.4 (contact: app-owner)"},
            timeout=6,
        )
        response.raise_for_status()
        payload = response.json()
        answered = True
        if payload:
            result = (float(payload[0]["lat"]), float(payload[0]["lon"]))
    except Exception:
        result = None
    finally:
        _geocode_diagnostics["live_calls"] += 1
        _geocode_diagnostics["live_seconds"] += time.perf_counter() - call_started

    # A definite "no such place" is cached too (as an empty list), so the same
    # unresolvable string isn't looked up again on every search. Network
    # errors are not cached, so a temporary outage doesn't stick.
    if answered:
        cache_set(cache_key, list(result) if result else [], keep_seconds=_GEOCODE_CACHE_TTL_SECONDS)
    return result


def _distance_miles(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 3958.7613 * 2 * math.asin(min(1.0, math.sqrt(h)))


def _location_matches(job_location: str, requested_location: str, distance_miles: int) -> bool:
    """Return True when the job is within the selected radius.

    The visible table always keeps the location supplied by the job posting.
    Coordinates are used only for filtering, so ZIP-code searches work without
    replacing real job locations with the entered ZIP code.
    """
    requested = _clean_location_text(requested_location)
    actual = _clean_location_text(job_location)
    if not requested:
        return True
    if requested.lower() == "remote" or "remote" in requested.lower():
        return "remote" in actual.lower()
    if not actual or actual.lower() in {"unknown", "not listed", "n/a"}:
        return False

    # Fast exact-text path avoids unnecessary network calls.
    req_lower = requested.lower()
    actual_lower = actual.lower()
    if req_lower == actual_lower or req_lower in actual_lower:
        return True

    requested_point = _geocode_location(requested)
    actual_point = _geocode_location(actual)
    if requested_point and actual_point:
        return _distance_miles(requested_point, actual_point) <= float(distance_miles)

    # Conservative fallback when a geocoder is temporarily unavailable.
    req_tokens = {t for t in re.findall(r"[a-z0-9]+", req_lower) if len(t) > 1}
    actual_tokens = {t for t in re.findall(r"[a-z0-9]+", actual_lower) if len(t) > 1}
    return bool(req_tokens & actual_tokens)


_PREWARM_INTERVAL_SECONDS = 25 * 60

# --- Search coverage tuning ------------------------------------------------
# Every source only returns a bounded, sampled slice of what's actually out
# there (see the "how can I add more coverage" discussion). These knobs
# trade search speed for how much of that slice gets pulled in -- tune here
# rather than editing the search logic itself.
ADZUNA_RESULTS_PER_PAGE = 40
# Adzuna page 1 is fetched with the size above; a second page is only
# fetched when page 1 came back completely full (implying more results
# likely exist), not for every query -- avoids doubling every request just
# to catch the minority of queries with deep result sets.
ADZUNA_FETCH_SECOND_PAGE_IF_FULL = True
# Every general Adzuna search must also mention at least one of these, so a
# role like "product engineer" is paired with the semiconductor industry.
ADZUNA_INDUSTRY_TERMS = (
    "semiconductor semiconductors silicon wafer wafers asic soc chip chips "
    "fab foundry ic analog mixed-signal rfic fpga dram nand packaging"
)
COMPANY_CONNECTOR_RESULT_LIMIT = 40
MAX_SEARCH_QUERIES = 32


def _prewarm_target_tasks() -> list[tuple[str, str]]:
    """(company, query) pairs worth fetching into the shared cache on startup.

    Greenhouse/Lever/SiTime connectors cache their whole board per company
    (see career_connectors/*.py), so a single call with any query warms every
    future query against them. Workday caches per company+query, so a small
    set of representative queries is warmed per Workday company instead.
    Direct-career-site "connectors" make no network call, so they're skipped.
    """
    board_level_types = {"greenhouse", "lever", "sitime_site", "ashby", "amazon_jobs"}
    representative_queries = build_queries(list(CAREER_PATHS.keys()), [], False)[:6]

    tasks: list[tuple[str, str]] = []
    for company, cfg in all_native_connectors().items():
        conn_type = cfg.get("type")
        if conn_type in board_level_types:
            tasks.append((company, ""))
        elif conn_type == "workday":
            tasks.extend((company, query) for query in representative_queries)
    return tasks


def _prewarm_cache_once() -> None:
    def warm(task: tuple[str, str]) -> None:
        company, query = task
        try:
            search_native_company(company=company, query=query, location="", limit=COMPANY_CONNECTOR_RESULT_LIMIT)
        except Exception:
            pass

    run_parallel(_prewarm_target_tasks(), warm, max_workers=6)


def _prewarm_loop() -> None:
    while True:
        _prewarm_cache_once()
        time.sleep(_PREWARM_INTERVAL_SECONDS)


@st.cache_resource(show_spinner=False)
def _start_cache_prewarmer() -> bool:
    """Starts the warm-up thread once per running app process.

    st.cache_resource memoizes this across every script rerun and every
    browser session sharing this process, so the thread is started exactly
    once, not on every interaction.
    """
    thread = threading.Thread(target=_prewarm_loop, daemon=True)
    thread.start()
    return True


_start_cache_prewarmer()


# --- Cross-source duplicate merging -----------------------------------
# When the same posting is found via both Adzuna and a direct company
# connector, prefer the connector's direct apply link/description over
# Adzuna's redirect link, instead of showing two separate rows. Matching is
# deliberately strict -- no loose fuzzy title similarity -- per two tiers:
#   1. Same company + matching requisition ID -> always merge (authoritative).
#   2. Same company + exact normalized title + compatible location -> merge.
# Anything less certain (e.g. "DFT Engineer II" vs "Senior DFT Engineer")
# is left as two separate rows rather than risk a wrong merge.
_CORP_SUFFIX_RE = re.compile(
    r"\b(corporation|corp|incorporated|inc|llc|ltd|co|company|technologies|technology|semiconductor|semiconductors)\b\.?",
    re.IGNORECASE,
)
_REQ_ID_RE = re.compile(r"req(?:uisition)?\s*(?:id|#|number)?[:\s#-]*([A-Za-z0-9][\w-]{3,})", re.IGNORECASE)
_ARRANGEMENT_SUFFIX_RE = re.compile(r"\(\s*(remote|onsite|on-site|on site|hybrid)\s*\)", re.IGNORECASE)


def _normalize_company_name(name: str) -> str:
    value = _CORP_SUFFIX_RE.sub("", str(name or "").lower())
    return re.sub(r"[^a-z0-9]+", "", value)


def _company_matches_green(target_company: str, posting_company: str) -> bool:
    """Loose containment match, same normalization/comparison style as
    _merge_adzuna_with_connectors -- an Adzuna posting's employer field is
    rarely byte-identical to our canonical company name (e.g. "ROHM
    Semiconductor USA" vs "ROHM Semiconductor")."""
    target = _normalize_company_name(target_company)
    posting = _normalize_company_name(posting_company)
    if not target or not posting:
        return False
    return target == posting or target in posting or posting in target


def _normalize_title_for_match(title: str) -> str:
    value = _ARRANGEMENT_SUFFIX_RE.sub(" ", str(title or "").lower())
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def _extract_requisition_id(job: dict) -> str | None:
    text = " ".join(str(job.get(k, "") or "") for k in ("description", "title"))
    match = _REQ_ID_RE.search(text)
    return match.group(1).strip().upper() if match else None


def _location_tokens_for_match(location: str) -> set[str]:
    tokens: set[str] = set()
    for part in re.split(r"[,/]+", str(location or "").lower()):
        part = part.strip()
        if len(part) >= 4 and not part.replace(" ", "").isdigit():
            tokens.add(part)
    return tokens


def _locations_compatible_for_match(a: str, b: str) -> bool:
    tokens_a, tokens_b = _location_tokens_for_match(a), _location_tokens_for_match(b)
    if not tokens_a or not tokens_b:
        return False
    return bool(tokens_a & tokens_b) or any(ta in tb or tb in ta for ta in tokens_a for tb in tokens_b)


def _merge_matched_job(connector_job: dict, adzuna_job: dict) -> dict:
    """Combine a matched pair: connector's direct posting wins on apply
    link/description/location/title, Adzuna only backfills salary when the
    connector posting doesn't already have structured salary data.
    """
    merged = dict(connector_job)
    if not (merged.get("salary_min") or merged.get("salary_max")) and (
        adzuna_job.get("salary_min") or adzuna_job.get("salary_max")
    ):
        merged["salary_min"] = adzuna_job.get("salary_min")
        merged["salary_max"] = adzuna_job.get("salary_max")
    if not merged.get("date_posted") and adzuna_job.get("date_posted"):
        merged["date_posted"] = adzuna_job["date_posted"]
        merged["created"] = adzuna_job.get("created", merged.get("created", ""))
    merged["source"] = f"{connector_job.get('source', 'Company site')} + Adzuna"
    return merged


def _merge_adzuna_with_connectors(all_jobs: list[dict]) -> list[dict]:
    adzuna_jobs = [j for j in all_jobs if str(j.get("source", "")) == "Adzuna"]
    connector_jobs = [j for j in all_jobs if str(j.get("source", "")).startswith("Native Career Connector")]
    other_jobs = [
        j for j in all_jobs
        if str(j.get("source", "")) != "Adzuna" and not str(j.get("source", "")).startswith("Native Career Connector")
    ]
    if not adzuna_jobs or not connector_jobs:
        return all_jobs

    # Precompute each connector job's normalized company/title/req-id once,
    # rather than recomputing (regex-heavy) values for every Adzuna job
    # compared against it -- this ran per-pair before, which was cheap only
    # because dedup now happens first; kept precomputed regardless since
    # there's no reason to redo the same regex work N times either way.
    connector_meta = [
        (
            _normalize_company_name(str(cj.get("company", ""))),
            _normalize_title_for_match(str(cj.get("title", ""))),
            _extract_requisition_id(cj),
            str(cj.get("location", "")),
        )
        for cj in connector_jobs
    ]

    matched_indices: set[int] = set()
    merged_results: list[dict] = []

    for adzuna_job in adzuna_jobs:
        adzuna_company_norm = _normalize_company_name(str(adzuna_job.get("company", "")))
        adzuna_title_norm = _normalize_title_for_match(str(adzuna_job.get("title", "")))
        adzuna_req = _extract_requisition_id(adzuna_job)
        adzuna_location = str(adzuna_job.get("location", ""))
        req_match_idx = None
        title_match_idx = None

        if adzuna_company_norm:
            for idx, (c_company_norm, c_title_norm, c_req, c_location) in enumerate(connector_meta):
                if idx in matched_indices or not c_company_norm:
                    continue
                if not (
                    adzuna_company_norm == c_company_norm
                    or adzuna_company_norm in c_company_norm
                    or c_company_norm in adzuna_company_norm
                ):
                    continue

                if adzuna_req and c_req and adzuna_req == c_req:
                    req_match_idx = idx
                    break

                if (
                    title_match_idx is None
                    and adzuna_title_norm and adzuna_title_norm == c_title_norm
                    and _locations_compatible_for_match(adzuna_location, c_location)
                ):
                    title_match_idx = idx

        best_idx = req_match_idx if req_match_idx is not None else title_match_idx
        if best_idx is not None:
            matched_indices.add(best_idx)
            merged_results.append(_merge_matched_job(connector_jobs[best_idx], adzuna_job))
        else:
            merged_results.append(adzuna_job)

    merged_results.extend(job for idx, job in enumerate(connector_jobs) if idx not in matched_indices)
    merged_results.extend(other_jobs)
    return merged_results


def _search_jobs(search_terms: str, location: str, distance_miles: int, selected_paths: list[str],
                 selected_keywords: list[str], selected_companies: list[str],
                 sources: list[str],
                 progress_callback=None) -> tuple[list[dict], list[str], dict]:
    """Search providers using only criteria explicitly approved by the user.

    progress_callback, if given, is called as callback(phase_label, completed, total, current_task)
    after each individual query/task finishes, so the UI can show live status.

    Returns (jobs, warnings, diagnostics) -- diagnostics currently reports
    how much of the search's time went into the live-geocode fallback, so a
    slow search can show *why* instead of it being a black box.
    """
    _geocode_diagnostics["live_calls"] = 0
    _geocode_diagnostics["live_seconds"] = 0.0
    _geocode_diagnostics["distinct_uncached"] = set()
    phase_seconds: dict[str, float] = {}

    warnings: list[str] = []
    all_jobs: list[dict] = []
    role_queries = build_queries(selected_paths, [], False)
    explicit_queries = [search_terms.strip()] if search_terms.strip() else []
    keyword_queries = [str(keyword).strip() for keyword in selected_keywords if str(keyword).strip()]
    queries = list(dict.fromkeys(explicit_queries + role_queries + keyword_queries))[:MAX_SEARCH_QUERIES]
    if not queries:
        return [], warnings, {"live_geocode_calls": 0, "live_geocode_seconds": 0.0}

    _phase_started = time.perf_counter()
    if "Adzuna" in sources:
        if get_secret("ADZUNA_APP_ID") and get_secret("ADZUNA_APP_KEY"):
            def adzuna_task(query: str):
                cache_key = make_key("adzuna", query, location, str(distance_miles), ADZUNA_INDUSTRY_TERMS)
                raw_jobs = cache_get(cache_key)
                if raw_jobs is None:
                    raw_jobs = search_adzuna(
                        query, location, results_per_page=ADZUNA_RESULTS_PER_PAGE,
                        distance_miles=distance_miles,
                        fetch_second_page_if_full=ADZUNA_FETCH_SECOND_PAGE_IF_FULL,
                        industry_terms=ADZUNA_INDUSTRY_TERMS,
                    )
                    cache_set(cache_key, raw_jobs)
                return [normalize_adzuna_job(raw, query) for raw in raw_jobs]

            def adzuna_progress(completed: int, total: int, task):
                if progress_callback:
                    progress_callback("Job boards (Adzuna)", completed, total, str(task))

            # Previously ran one query at a time (up to 24 sequential API round-trips).
            # A modest worker count keeps this comfortably under typical free-tier
            # rate limits while still cutting wall-clock time substantially.
            results, errors = run_parallel(
                queries, adzuna_task, max_workers=5,
                progress_callback=adzuna_progress if progress_callback else None,
            )
            for jobs in results:
                all_jobs.extend(jobs)
            warnings.extend(f"Adzuna search failed: {message}" for message in errors)
        else:
            warnings.append("Adzuna is selected, but its API credentials are missing.")

    phase_seconds["adzuna_fetch"] = time.perf_counter() - _phase_started
    _phase_started = time.perf_counter()

    def _run_connector_phase(phase_label: str, companies: list[str]) -> None:
        if not companies:
            return
        tasks = [
            (company, query)
            for query in queries
            for company in companies
            if should_search_company_query(company, query)
        ]

        def search_task(task: tuple[str, str]):
            # Each connector caches its own live fetch at the right granularity
            # (e.g. Workday per company+query, Greenhouse/Lever/SiTime per
            # company board) -- see career_connectors/*.py -- so no cache
            # wrapper is needed here.
            company, query = task
            return search_native_company(company=company, query=query, location=location, limit=COMPANY_CONNECTOR_RESULT_LIMIT)

        def connector_progress(completed: int, total: int, task):
            if progress_callback:
                company, query = task
                progress_callback(phase_label, completed, total, f"{company} — {query}")

        results, errors = run_parallel(
            tasks, search_task, max_workers=12,
            progress_callback=connector_progress if progress_callback else None,
        )
        for jobs in results:
            all_jobs.extend(jobs)
        warnings.extend(f"Company connector failed: {message}" for message in errors)

    def _run_green_company_adzuna_phase(companies: list[str]) -> None:
        # Green companies mostly have no public ATS feed (that's why they're
        # on the direct_career_site fallback at all), and that connector
        # type only ever returns a single generic "open this company's
        # search page" link -- never real, matchable postings. Adzuna
        # already has real listings and is already integrated, so this
        # scopes Adzuna itself to each selected green company (query =
        # "<company> <role/keyword>") instead of trying to scrape each
        # company's own site.
        if not companies:
            return
        if not (get_secret("ADZUNA_APP_ID") and get_secret("ADZUNA_APP_KEY")):
            warnings.append("Green companies search uses Adzuna, but its API credentials are missing.")
            return

        tasks = [(company, query) for company in companies for query in queries]

        def green_task(task: tuple[str, str]):
            company, query = task
            combined_query = f"{company} {query}"
            cache_key = make_key("adzuna_green", company, query, location, str(distance_miles))
            raw_jobs = cache_get(cache_key)
            if raw_jobs is None:
                raw_jobs = search_adzuna(
                    combined_query, location, results_per_page=ADZUNA_RESULTS_PER_PAGE,
                    distance_miles=distance_miles,
                )
                cache_set(cache_key, raw_jobs)
            normalized = [normalize_adzuna_job(raw, combined_query) for raw in raw_jobs]
            # Adzuna's `what` is free-text, so "<company> <role>" can surface
            # postings that merely mention the company in passing -- keep
            # only postings whose own employer field actually matches the
            # company we searched for.
            return [j for j in normalized if _company_matches_green(company, str(j.get("company", "")))]

        def green_progress(completed: int, total: int, task):
            if progress_callback:
                company, query = task
                progress_callback("Green companies", completed, total, f"{company} — {query}")

        results, errors = run_parallel(
            tasks, green_task, max_workers=5,
            progress_callback=green_progress if progress_callback else None,
        )
        for jobs in results:
            all_jobs.extend(jobs)
        warnings.extend(f"Green company search failed: {message}" for message in errors)

    # Green companies are a separate, independently-selectable source (a
    # user-curated priority list) -- selected_companies is shared across
    # both groups, split here by GREEN_COMPANIES_SET membership so each
    # source checkbox only searches its own group.
    non_green_companies = [c for c in selected_companies if c not in GREEN_COMPANIES_SET]
    green_selected_companies = [c for c in selected_companies if c in GREEN_COMPANIES_SET]

    if "Company career sites" in sources:
        _run_connector_phase("Company career sites", non_green_companies)

    if "Green companies" in sources:
        _run_green_company_adzuna_phase(green_selected_companies)

    phase_seconds["connector_fetch"] = time.perf_counter() - _phase_started
    _phase_started = time.perf_counter()

    all_jobs = [
        job for job in all_jobs
        if not str(job.get("title", "")).strip().lower().startswith("open ")
        and "career search" not in str(job.get("title", "")).strip().lower()
    ]

    # Exact deduplication first (cheap, O(n), no network calls) -- the same
    # real posting often appears once per matching query (e.g. "DFT
    # engineer", "test engineer", "scan engineer" can all match one real
    # posting), so all_jobs here can be many times larger than the number of
    # distinct postings. Doing this before location-matching (below) and the
    # cross-source merge matters a lot: location-matching can fall back to a
    # live, throttled (~1 req/sec) geocoding call for any job location not
    # in the static hub-city table, so running it once per distinct posting
    # instead of once per raw (duplicated) entry directly cuts how many of
    # those slow calls happen.
    unique: dict[tuple[str, str, str, str], dict] = {}
    for job in all_jobs:
        key = (
            str(job.get("title", "")).strip().lower(),
            str(job.get("company", "")).strip().lower(),
            str(job.get("location", "")).strip().lower(),
            str(job.get("apply_link", "")).split("?", 1)[0].rstrip("/").lower(),
        )
        unique[key] = job

    # Job boards match queries loosely ("qualification engineer" returns
    # "Mechanical Engineer"), so keep only postings whose title contains at
    # least one distinctive term from the search, its role categories, or
    # approved keywords. Done before the location filter so off-topic
    # postings never cost a live geocoding lookup.
    relevance_terms = _title_relevance_terms(search_terms, selected_paths, selected_keywords)
    if relevance_terms:
        unique = {
            key: job for key, job in unique.items()
            if _title_relevance_score(job.get("title", ""), relevance_terms) > 0
        }

    phase_seconds["filter_dedup"] = time.perf_counter() - _phase_started
    _phase_started = time.perf_counter()

    # Adzuna results used to skip this check, on the assumption that Adzuna's
    # own server-side 'where'/'distance' filter (job_sources/adzuna.py) made
    # a second check redundant. That assumption doesn't hold: Adzuna's own
    # `location.display_name` -- the same field shown to the user -- is
    # sometimes an unresolvable, nonexistent place name (e.g. "Philatelic,
    # Alameda County" returns zero results from a geocoder), which Adzuna
    # itself generated for postings with vague/imprecise source addresses.
    # Applying the same distance check uniformly catches those: a location
    # that fails to geocode falls back to token-overlap against the
    # requested location below, which correctly rejects a fabricated place
    # name that shares no words with the search location.
    unique = {
        key: job for key, job in unique.items()
        if _location_matches(str(job.get("location", "")), location, distance_miles)
    }

    phase_seconds["location_filter"] = time.perf_counter() - _phase_started
    _phase_started = time.perf_counter()

    # Upgrade Adzuna postings to a merged record with the direct company
    # apply link whenever a same-company posting can be matched with high
    # confidence (requisition ID, or exact normalized title + compatible
    # location) -- see _merge_adzuna_with_connectors for the match rules.
    merged = _merge_adzuna_with_connectors(list(unique.values()))

    phase_seconds["merge"] = time.perf_counter() - _phase_started

    diagnostics = {
        "live_geocode_calls": _geocode_diagnostics["live_calls"],
        "live_geocode_seconds": _geocode_diagnostics["live_seconds"],
        "live_geocode_distinct": len(_geocode_diagnostics["distinct_uncached"]),
        "phase_seconds": phase_seconds,
    }
    return merged, warnings, diagnostics


def _suggest_career_levels(resume_text: str) -> list[str]:
    """Suggest plausible levels from explicit résumé evidence, without auto-selecting."""
    text = re.sub(r"\s+", " ", (resume_text or "").lower())
    levels: list[str] = []

    # Explicit titles are the strongest evidence.
    if re.search(r"\b(director|head of|vice president|vp)\b", text):
        levels.append("Director")
    if re.search(r"\b(manager|managed a team|people manager)\b", text):
        levels.append("Manager")
    if re.search(r"\bprincipal\b", text):
        levels.append("Principal Engineer")
    if re.search(r"\bstaff\b", text):
        levels.append("Staff Engineer")
    if re.search(r"\b(senior|sr\.?)\b", text):
        levels.append("Senior Engineer")

    # Estimate breadth of experience only as a secondary signal.
    years = [int(y) for y in re.findall(r"\b(?:19|20)\d{2}\b", text)]
    span = max(years) - min(years) if len(years) >= 2 else 0
    stated = [int(n) for n in re.findall(r"\b(\d{1,2})\+?\s+years?\b", text)]
    experience_years = max([span, *stated], default=0)
    leadership = bool(re.search(r"\b(led|lead|mentored|owned|ownership|cross-functional|architected)\b", text))

    if experience_years >= 10 and leadership and "Staff Engineer" not in levels:
        levels.append("Staff Engineer")
    if experience_years >= 5 and "Senior Engineer" not in levels:
        levels.append("Senior Engineer")
    if "Engineer" not in levels:
        levels.append("Engineer")

    order = ["Engineer", "Senior Engineer", "Staff Engineer", "Principal Engineer", "Manager", "Director"]
    return [level for level in order if level in levels][:3]


def _suggest_from_resume(resume_text: str) -> dict[str, list[str]]:
    """Suggest categories, keywords, supporting titles, and career levels.

    Suggestions are advisory. Only options explicitly selected by the user are
    used for search or deterministic keyword ranking.
    """
    text = re.sub(r"\s+", " ", (resume_text or "").lower())
    scored: list[tuple[int, str, list[str]]] = []
    for category, terms in CAREER_PATHS.items():
        matches = []
        for term in terms:
            term_l = term.lower()
            if term_l in text:
                matches.append(term)
        title_hits = [t for t in CAREER_PATH_ROLE_QUERIES.get(category, []) if t.lower() in text]
        score = len(set(m.lower() for m in matches)) + 2 * len(title_hits)
        if score:
            scored.append((score, category, matches))
    scored.sort(key=lambda item: (-item[0], item[1]))
    top = scored[:6]
    categories = [category for _, category, _ in top]
    titles: list[str] = []
    keywords: list[str] = []
    for _, category, matches in top:
        for title in CAREER_PATH_ROLE_QUERIES.get(category, [])[:3]:
            if title not in titles:
                titles.append(title)
        for keyword in matches[:5]:
            if keyword not in keywords:
                keywords.append(keyword)
    return {
        "categories": categories,
        "titles": titles[:8],
        "keywords": keywords[:16],
        "levels": _suggest_career_levels(resume_text),
    }


def _save_results(df: pd.DataFrame, meta: dict) -> None:
    st.session_state["search_results_df"] = df
    st.session_state["search_results_meta"] = meta
    save_last_search(df.to_dict("records"), meta)


def _restore_results() -> None:
    if "search_results_df" in st.session_state:
        return
    rows, meta = load_last_search()
    relevance_terms = (meta or {}).get("relevance_terms") or []
    if relevance_terms:
        rows = [row for row in rows if _title_relevance_score(row.get("title", ""), relevance_terms) > 0]
    if rows:
        st.session_state["search_results_df"] = _sort_jobs(
            pd.DataFrame(rows), (meta or {}).get("search_keywords") or [], relevance_terms,
            (meta or {}).get("search_terms") or "",
        )
        st.session_state["search_results_meta"] = meta
        st.session_state["search_performed"] = True


USER_COMPANIES = load_user_company_connectors()
GREEN_COMPANIES_SET = set(GREEN_COMPANIES)
ALL_COMPANIES = sorted(set(TARGET_COMPANIES) | set(USER_COMPANIES) | GREEN_COMPANIES_SET)
DEFAULT_COMPANIES = [c for c in ["Intel", "AMD", "NVIDIA", "Apple", "KLA", "Applied Materials", "Lam Research", "SiTime", "Micron", "Texas Instruments", "Advantest", "Teradyne", "Cadence", "Synopsys", "Keysight"] if c in ALL_COMPANIES]

st.session_state.setdefault("role_categories", ["DFT / Test Engineering", "Product Engineering", "Validation Engineering", "Reliability Engineering", "Manufacturing / NPI"])
st.session_state.setdefault("sources", ["Adzuna", "Company career sites"])
st.session_state.setdefault("companies", DEFAULT_COMPANIES)
st.session_state.setdefault("prioritize_preferred_companies", True)
st.session_state.setdefault("levels", ["Engineer", "Senior Engineer"])
st.session_state.setdefault("custom_roles", [])
st.session_state.setdefault("smart_apply_resume", "")
st.session_state.setdefault("selected_search_job_id", None)
st.session_state.setdefault("selected_search_job", None)
st.session_state.setdefault("search_performed", False)
st.session_state.setdefault("resume_suggestions", {})
st.session_state.setdefault("search_resume_signature", "")
st.session_state.setdefault("search_resume_text", "")
st.session_state.setdefault("search_keywords", [])
st.session_state.setdefault("resume_advisor_open", True)
st.session_state.setdefault("resume_apply_message", "")
st.session_state.setdefault("v8_location", "San Jose, CA")

# A browser reconnect (e.g. the WebSocket dropping after the tab sits idle
# for a while) starts a brand-new, empty session_state -- restore the last
# search from disk so that doesn't look like losing your results and
# needing to search again.
_restore_results()

# Apply résumé-advisor choices before the top filter widgets are created.
# Streamlit widgets keep their own keyed state, so changing only the backing
# lists after the widgets have rendered is not enough. This pending-update
# step synchronises both the model state and each visible checkbox.
pending_settings = st.session_state.pop("pending_resume_search_settings", None)
if pending_settings:
    pending_categories = pending_settings.get("categories", [])
    pending_levels = pending_settings.get("levels", [])
    pending_keywords = pending_settings.get("keywords", [])

    # Each "Apply Selected Search Settings" click is a complete statement of
    # what should be selected, not a delta -- replace, don't merge, so
    # deselecting a previously-applied suggestion actually removes it instead
    # of leaving it permanently stuck on.
    st.session_state["role_categories"] = list(dict.fromkeys(pending_categories))
    st.session_state["levels"] = list(dict.fromkeys(pending_levels))
    st.session_state["search_keywords"] = list(dict.fromkeys(pending_keywords))

    all_role_options = list(CAREER_PATHS) + st.session_state.get("custom_roles", [])
    for role in all_role_options:
        st.session_state[f"v8_role_{role}"] = role in st.session_state["role_categories"]
    for level in ["Engineer", "Senior Engineer", "Staff Engineer", "Principal Engineer", "Manager", "Director"]:
        st.session_state[f"v8_level_{level}"] = level in st.session_state["levels"]

    st.session_state["resume_advisor_open"] = False
    st.session_state["resume_apply_message"] = (
        f"Applied {len(pending_categories)} role categor"
        f"{'y' if len(pending_categories) == 1 else 'ies'}, "
        f"{len(pending_levels)} career level{'s' if len(pending_levels) != 1 else ''}, and "
        f"{len(pending_keywords)} keyword{'s' if len(pending_keywords) != 1 else ''}."
    )

@st.cache_data(show_spinner=False)
def _icon_data_uri(name: str) -> str:
    """Base64 data URI for a tab icon (480x480 source).

    Streamlit tab labels render inline markdown images at font height, but
    only from a URL or data URI -- a local file path isn't reachable by the
    browser -- so each icon is embedded directly rather than referenced by
    path. Cached since the bytes never change during the process lifetime.

    Uses the 480px crop, not the older 48px thumbnail: the icons are now
    displayed much larger, and upscaling a 48px source that big would look
    visibly blurry -- this source resolution stays crisp at the size used.
    """
    path = Path("assets/icons") / f"{name}_large.png"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


# Tab labels are plain text on purpose -- confirmed by testing (three
# isolated repros against a live Streamlit instance) that embedding a
# markdown image in a tab label breaks programmatic tab switching via
# st.session_state[key]: with an image in the label, setting the session
# state key to a target label silently fails and the tabs stay on the
# current one, no error, regardless of the image's size. Icons are applied
# purely visually via CSS background-image instead (see the tab CSS block),
# fully decoupled from the label text used for widget-state matching.
TAB_LABELS = {
    "Job Search": "Job Search",
    "Smart Apply": "Smart Apply",
    "Career Coach": "Career Coach",
    "Tracker": "Tracker",
}

# Per-tab icon, applied as a CSS background-image via position (1st/2nd/3rd/
# 4th tab) rather than embedded in the label markup -- see the TAB_LABELS
# comment above for why. Declared here (not in the main <style> block near
# the top of the file) because it needs _icon_data_uri, which isn't defined
# yet at that point in the script.
st.markdown(
    f"""
    <style>
    div[role="tablist"] button[data-baseweb="tab"]:nth-child(1) {{background-image:url({_icon_data_uri('job_search')}) !important;}}
    div[role="tablist"] button[data-baseweb="tab"]:nth-child(2) {{background-image:url({_icon_data_uri('smart_apply')}) !important;}}
    div[role="tablist"] button[data-baseweb="tab"]:nth-child(3) {{background-image:url({_icon_data_uri('career_coach')}) !important;}}
    div[role="tablist"] button[data-baseweb="tab"]:nth-child(4) {{background-image:url({_icon_data_uri('application_tracker')}) !important;}}
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown('<div class="sca-title">Semiconductor Career Assistant</div>', unsafe_allow_html=True)
st.markdown('<div class="sca-subtitle">Find, prepare for, and track semiconductor opportunities in one focused workspace.</div>', unsafe_allow_html=True)

# Deliberately no key/on_change here -- programmatic tab-switching
# (st.session_state[key] = <label>) was tried and dropped. It worked the
# first time a given tab was selected that way, but silently reverted to a
# different tab on the next unrelated widget interaction after being
# programmatically re-selected a second, non-consecutive time -- reproduced
# reliably in isolation, unrelated to widget keys or on_change value, no
# exception anywhere. See BUG_REPORT_streamlit_tabs.md. Manual clicks on the
# tab bar have been 100% reliable in every test, so navigation now relies
# on the user clicking the tab themselves (see the "Smart Apply" button's
# confirmation message) instead of an automatic jump.
job_tab, smart_tab, coach_tab, tracker_tab = st.tabs(
    [TAB_LABELS["Job Search"], TAB_LABELS["Smart Apply"], TAB_LABELS["Career Coach"], TAB_LABELS["Tracker"]]
)

with job_tab:
    # Presentation-only rebuild: original v9.6 widget keys and search variables are preserved.
    with st.container(key="indeed_search_shell"):
        c1, c2, c3 = st.columns([5.0, 3.0, 1.35], gap="small", vertical_alignment="center")
        with c1:
            search_terms = st.text_input(
                "Job title, skills, or keywords",
                placeholder="Job title, keywords, or company",
                key="v8_terms",
                label_visibility="collapsed",
            )
        with c2:
            # Fuzzy-filtered suggestions as you type, applied the instant you
            # pick one -- no Enter needed. accept_new_options still lets you
            # type a ZIP code or any place not in the suggestion list.
            location = st.selectbox(
                "Where",
                options=LOCATION_SUGGESTIONS,
                accept_new_options=True,
                filter_mode="fuzzy",
                placeholder="City, state, ZIP, or Remote",
                key="v8_location",
                label_visibility="collapsed",
            )
            location = (location or "").strip()
        with c3:
            search_clicked = st.button("Search", type="primary", width="stretch")

    def _add_custom_role() -> None:
        # Runs as the text_input's on_change callback, so pressing Enter
        # applies the role immediately -- no separate "Add role" click needed.
        role = st.session_state.get("v8_new_role", "").strip()
        if not role:
            return
        if role not in st.session_state["custom_roles"]:
            st.session_state["custom_roles"].append(role)
        if role not in st.session_state["role_categories"]:
            st.session_state["role_categories"].append(role)
        st.session_state[f"v8_role_{role}"] = True
        st.session_state["v8_new_role"] = ""

    with st.container(key="search_filter_row"):
        f1, f2, f3, f4, f5, f6, f7, f8 = st.columns([1.25, 1.18, .92, .92, 1.02, .92, 1.18, .98], gap="small")
        with f1:
            with st.popover(f"Role Category ({len(st.session_state['role_categories'])})", width="stretch"):
                selected = []
                options = list(CAREER_PATHS) + st.session_state["custom_roles"]
                for role in options:
                    if st.checkbox(role, value=role in st.session_state["role_categories"], key=f"v8_role_{role}"):
                        selected.append(role)
                st.text_input(
                    "Add your own keyword",
                    placeholder="Signal Integrity",
                    key="v8_new_role",
                    on_change=_add_custom_role,
                )
                st.session_state["role_categories"] = selected
        with f2:
            with st.popover(f"Career Level ({len(st.session_state['levels'])})", width="stretch"):
                chosen = []
                for level in ["Engineer", "Senior Engineer", "Staff Engineer", "Principal Engineer", "Manager", "Director"]:
                    if st.checkbox(level, value=level in st.session_state["levels"], key=f"v8_level_{level}"):
                        chosen.append(level)
                st.session_state["levels"] = chosen
        with f3:
            distance_label = st.selectbox("Distance", ["5 miles", "10 miles", "25 miles", "50 miles", "100 miles"], index=2, key="v8_distance", label_visibility="collapsed")
            distance_miles = int(distance_label.split()[0])
        with f4:
            salary_floor = st.selectbox("Minimum salary", [0, 80000, 100000, 120000, 150000, 180000, 200000], format_func=lambda x: "Salary" if x == 0 else f"${x:,.0f}+", key="v8_salary", label_visibility="collapsed")
        with f5:
            date_choice = st.selectbox("Date Posted", ["Any time", "Last 24 hours", "Last 3 days", "Last 7 days", "Last 14 days", "Last 30 days"], format_func=lambda x: "Date Posted" if x == "Any time" else x, label_visibility="collapsed", key="v8_date")
        with f6:
            def _on_source_toggle(source: str) -> None:
                # Same fix, same reason, as the Companies popover's
                # _toggle_company: mutate session_state["sources"] directly
                # in the callback (which runs before this popover's trigger
                # label is generated on the next render) instead of
                # rebuilding it inline after the checkboxes -- otherwise the
                # "Sources (N)" label always lags one interaction behind.
                checked = st.session_state.get(f"v8_source_{source}", False)
                if checked and source not in st.session_state["sources"]:
                    st.session_state["sources"].append(source)
                elif not checked and source in st.session_state["sources"]:
                    st.session_state["sources"].remove(source)

                if source == "Green companies" and checked:
                    # Turning the source on selects exactly the green
                    # companies -- replacing whatever was selected before,
                    # not adding on top of it, so "Companies (N)" always
                    # matches what you'd expect from checking this one box.
                    # Turning it back off deliberately leaves the selection
                    # alone rather than clearing it.
                    green_set = set(GREEN_COMPANIES)
                    for company in st.session_state["companies"]:
                        if company not in green_set:
                            st.session_state[f"v8_company_{company}"] = False
                    st.session_state["companies"] = list(GREEN_COMPANIES)
                    for company in GREEN_COMPANIES:
                        st.session_state[f"v8_company_{company}"] = True

            with st.popover(f"Sources ({len(st.session_state['sources'])})", width="stretch"):
                for source in ["Adzuna", "Company career sites", "Green companies"]:
                    st.checkbox(
                        source, value=source in st.session_state["sources"],
                        key=f"v8_source_{source}", on_change=_on_source_toggle, args=(source,),
                    )
        with f7:
            # Everything here runs as an on_click/on_change callback rather
            # than being handled inline after an `if st.button(...):` check.
            # Callbacks run *before* the script (re)renders, which matters
            # specifically because the popover's own trigger label
            # ("Companies (N)") is generated at the very top of the
            # `with st.popover(...)` call, before any of this code runs -- a
            # state change handled inline, later in that same pass, can't
            # retroactively fix a label already rendered earlier in it, and
            # only catches up on the *next* interaction. A callback runs
            # before the label is generated at all, so both stay consistent
            # together in one pass, with no extra st.rerun() round-trip.
            #
            # Every checkbox for a company that matches the current filter
            # stays visible and just toggles checked/unchecked -- nothing
            # disappears from view when deselected, only when the filter
            # itself changes.
            def _toggle_company(company: str) -> None:
                checked = st.session_state.get(f"v8_company_{company}", False)
                if checked and company not in st.session_state["companies"]:
                    st.session_state["companies"].append(company)
                elif not checked and company in st.session_state["companies"]:
                    st.session_state["companies"].remove(company)

            def _select_all_filtered(companies_shown: list[str]) -> None:
                for company in companies_shown:
                    if company not in st.session_state["companies"]:
                        st.session_state["companies"].append(company)
                    st.session_state[f"v8_company_{company}"] = True

            def _deselect_all_filtered(companies_shown: list[str]) -> None:
                for company in companies_shown:
                    if company in st.session_state["companies"]:
                        st.session_state["companies"].remove(company)
                    st.session_state[f"v8_company_{company}"] = False

            def _add_company_from_url() -> None:
                url = st.session_state.get("v8_company_url", "")
                try:
                    company_name, _ = save_user_company_url(url)
                    if company_name not in st.session_state["companies"]:
                        st.session_state["companies"].append(company_name)
                    st.session_state[f"v8_company_{company_name}"] = True
                    st.session_state["v8_company_add_result"] = ("success", f"Added {company_name}.")
                except ValueError as exc:
                    st.session_state["v8_company_add_result"] = ("error", str(exc))

            def _delete_user_company(company: str) -> None:
                remove_user_company(company)
                if company in st.session_state["companies"]:
                    st.session_state["companies"].remove(company)
                st.session_state.pop(f"v8_company_{company}", None)

            def _company_checkbox_value(company: str) -> dict:
                # Select all / Deselect all write the checkbox keys directly;
                # passing value= as well makes Streamlit warn ("created with a
                # default value but also had its value set via the Session
                # State API"). Only seed the default on first draw.
                if f"v8_company_{company}" in st.session_state:
                    return {}
                return {"value": company in st.session_state["companies"]}

            def _sync_company(company: str, checked: bool) -> None:
                if checked and company not in st.session_state["companies"]:
                    st.session_state["companies"].append(company)
                elif not checked and company in st.session_state["companies"]:
                    st.session_state["companies"].remove(company)

            # The checkboxes are the source of truth. After a browser
            # reconnect Streamlit restores every checkbox's ticked state but
            # starts "companies" over from the 15 defaults, so the label and
            # the search used 15 while every box still showed as selected.
            for company in ALL_COMPANIES:
                company_key = f"v8_company_{company}"
                if company_key in st.session_state:
                    _sync_company(company, bool(st.session_state[company_key]))

            with st.popover(f"Companies ({len(st.session_state['companies'])})", width="stretch"):
                company_filter = st.text_input("Find a company", placeholder="Intel", key="v8_company_filter")
                filtered_companies = [c for c in ALL_COMPANIES if company_filter.lower() in c.lower()]

                action1, action2 = st.columns(2)
                with action1:
                    st.button(
                        "Select all", key="v8_company_select_all", width="stretch",
                        disabled=not filtered_companies,
                        on_click=_select_all_filtered, args=(filtered_companies,),
                    )
                with action2:
                    st.button(
                        "Deselect all", key="v8_company_deselect_all", width="stretch",
                        disabled=not filtered_companies,
                        on_click=_deselect_all_filtered, args=(filtered_companies,),
                    )

                if company_filter.strip() and not filtered_companies:
                    # Nothing matched what they typed -- surface the
                    # add-your-own-company form immediately instead of making
                    # them scroll past an empty list to find it.
                    st.info(f"No company matches “{company_filter.strip()}”. Add its career site below.")
                else:
                    for company in filtered_companies:
                        # Only the checkbox's displayed label changes here --
                        # the value passed to _toggle_company/session_state
                        # stays the plain company name, so this is purely
                        # visual grouping, not a second identity for the
                        # same company.
                        company_label = f"🟢 {company}" if company in GREEN_COMPANIES_SET else company
                        if company in USER_COMPANIES:
                            # A company you added yourself (not one of the
                            # built-in defaults) can be removed entirely, not
                            # just deselected -- otherwise a typo'd entry has
                            # no way to be cleaned up from within the app.
                            box_col, delete_col = st.columns([6, 1])
                            with box_col:
                                _sync_company(company, st.checkbox(
                                    company_label,
                                    **_company_checkbox_value(company),
                                    key=f"v8_company_{company}",
                                    on_change=_toggle_company,
                                    args=(company,),
                                ))
                            with delete_col:
                                st.button(
                                    "🗑", key=f"v8_company_delete_{company}",
                                    help=f"Remove {company}",
                                    on_click=_delete_user_company, args=(company,),
                                )
                        else:
                            _sync_company(company, st.checkbox(
                                company_label,
                                **_company_checkbox_value(company),
                                key=f"v8_company_{company}",
                                on_change=_toggle_company,
                                args=(company,),
                            ))

                st.divider()
                st.markdown("**Add Company Career Site**")
                st.caption("Not in the list above? Add its career page URL directly.")
                st.text_input("Career-page URL", placeholder="https://company.com/careers", key="v8_company_url")
                st.button("Add company", key="v8_add_company", on_click=_add_company_from_url)
                add_result = st.session_state.pop("v8_company_add_result", None)
                if add_result:
                    status, message = add_result
                    (st.success if status == "success" else st.error)(message)
        with f8:
            with st.popover("More Filters", width="stretch"):
                st.markdown("**Work arrangement**")
                arrangements = []
                for option in ["On-site", "Hybrid", "Remote"]:
                    if st.checkbox(option, value=option in st.session_state.get("v8_arrangement_saved", []), key=f"v8_arrangement_{option}"):
                        arrangements.append(option)
                st.session_state["v8_arrangement_saved"] = arrangements
                st.markdown("**Employment type**")
                employment_types = []
                for option in ["Full-time", "Contract", "Part-time", "Internship", "Temporary"]:
                    if st.checkbox(option, value=option in st.session_state.get("v8_employment_saved", []), key=f"v8_employment_{option}"):
                        employment_types.append(option)
                st.session_state["v8_employment_saved"] = employment_types
                st.markdown("**Ranking**")
                st.checkbox(
                    "Prioritize preferred semiconductor companies",
                    key="prioritize_preferred_companies",
                )
                st.caption(
                    "Prioritize selected semiconductor employers when otherwise similar jobs have "
                    "equal relevance. This does not hide jobs from other companies."
                )

    resume_collapsed = bool(st.session_state.get("search_resume_signature")) and not st.session_state.get("resume_advisor_open", True)
    if not resume_collapsed:
        st.markdown("#### Résumé (optional)")
        st.caption("Upload it once for Smart Apply and optional search suggestions. Only keywords you explicitly approve can affect deterministic ranking.")
    uploader_col, inline_status_col = st.columns([1.4, 2.6], vertical_alignment="center")
    with uploader_col:
        search_resume = st.file_uploader(
            "Upload résumé",
            type=["txt", "pdf", "docx"],
            key="v9_search_resume_upload",
            label_visibility="collapsed",
        )
    if search_resume is not None:
        # Identify the actual file contents so checkbox-triggered Streamlit
        # reruns do not re-parse the upload or make the recommendation panel
        # disappear.
        try:
            resume_bytes = search_resume.getvalue()
        except AttributeError:
            search_resume.seek(0)
            resume_bytes = search_resume.read()
            search_resume.seek(0)
        resume_signature = hashlib.sha256(resume_bytes).hexdigest()

        if resume_signature != st.session_state.get("search_resume_signature", ""):
            extracted_resume = extract_resume_text(search_resume)
            if extracted_resume:
                st.session_state["search_resume_signature"] = resume_signature
                st.session_state["search_resume_text"] = extracted_resume
                st.session_state["smart_apply_resume"] = extracted_resume
                # Shared with the Smart Apply tab's own uploader (see
                # active_resume_signature there) so a résumé uploaded here
                # actually reaches Smart Apply instead of requiring a
                # second, separate upload.
                st.session_state["active_resume_signature"] = resume_signature
                # Recommendations appear immediately after a successful upload.
                st.session_state["resume_suggestions"] = _suggest_from_resume(extracted_resume)
                st.session_state["resume_advisor_open"] = True
                st.session_state["resume_apply_message"] = ""
                # Clear only suggestion-widget choices from an older résumé.
                for key in list(st.session_state.keys()):
                    if key.startswith(("v9_suggest_category_", "v92_suggest_category_", "v92_suggest_level_", "v92_suggest_keyword_")):
                        del st.session_state[key]
            else:
                st.session_state["search_resume_signature"] = ""
                st.session_state["search_resume_text"] = ""
                st.session_state["resume_suggestions"] = {}
        else:
            extracted_resume = st.session_state.get("search_resume_text", "")

        if extracted_resume:
            suggestions = st.session_state.get("resume_suggestions", {})
            categories = suggestions.get("categories", [])
            titles = suggestions.get("titles", [])
            keywords = suggestions.get("keywords", [])
            suggested_levels = suggestions.get("levels", [])

            filename = getattr(search_resume, "name", "Uploaded résumé")

            if not st.session_state.get("resume_advisor_open", True):
                status_text = f"Résumé uploaded — {filename}"
                if st.session_state.get("resume_apply_message"):
                    status_text += f". {st.session_state['resume_apply_message']}"
                status_html = f'<div class="resume-status-inline">&#10003; {status_text}</div>'
                with inline_status_col:
                    st.markdown(status_html, unsafe_allow_html=True)

                action1, action2, _spacer = st.columns([1, 1, 3.4])
                with action1:
                    if st.button("Review suggestions", key="v96_reopen_resume_advisor", width="stretch"):
                        active_categories = st.session_state.get("role_categories", [])
                        active_levels = st.session_state.get("levels", [])
                        active_keywords = st.session_state.get("search_keywords", [])
                        for category in categories:
                            st.session_state[f"v92_suggest_category_{category}"] = category in active_categories
                        for level in suggested_levels:
                            st.session_state[f"v92_suggest_level_{level}"] = level in active_levels
                        for keyword in keywords:
                            st.session_state[f"v92_suggest_keyword_{keyword}"] = keyword in active_keywords
                        st.session_state["resume_advisor_open"] = True
                        st.rerun()
                with action2:
                    if st.button("Clear settings", key="v96_clear_resume_settings", width="stretch"):
                        st.session_state["search_keywords"] = []
                        st.session_state["role_categories"] = []
                        st.session_state["levels"] = []
                        for key in list(st.session_state.keys()):
                            if key.startswith(("v8_role_", "v8_level_", "v92_suggest_category_", "v92_suggest_level_", "v92_suggest_keyword_")):
                                st.session_state.pop(key, None)
                        st.session_state["resume_advisor_open"] = True
                        st.rerun()
            else:
                st.markdown("##### Recommended search settings from your résumé")
                st.caption("Choose only the settings you want the search to use.")
                st.caption("Approved keywords are explicit search signals. Title matches receive more weight than description matches.")
                st.caption(
                    "💡 Select every keyword and role category that genuinely applies to you, not just one or two. "
                    "Jobs that match several keywords from the same category rank higher than a job that only "
                    "shares one common word with your search -- so a fuller selection gives more relevant results, "
                    "not just more of them."
                )

                keyword_col, category_col, level_col = st.columns([2.6, 1.3, 1], gap="large")
                with keyword_col:
                    st.markdown("**Search keywords suggested from your résumé**")
                    chosen_keywords = []
                    if keywords:
                        keyword_columns = st.columns(3)
                        for index, keyword in enumerate(keywords):
                            with keyword_columns[index % 3]:
                                if st.checkbox(keyword, key=f"v92_suggest_keyword_{keyword}"):
                                    chosen_keywords.append(keyword)
                        # A ticked keyword box is already an explicit choice,
                        # so it takes effect on the next search without also
                        # requiring "Apply Selected Search Settings" (which is
                        # still needed for categories and levels, since those
                        # drive the filter widgets above).
                        st.session_state["search_keywords"] = list(chosen_keywords)
                    else:
                        st.caption("No additional search keywords were found.")

                with category_col:
                    st.markdown("**Role categories**")
                    chosen_categories = []
                    if categories:
                        for category in categories:
                            if st.checkbox(category, key=f"v92_suggest_category_{category}"):
                                chosen_categories.append(category)
                    else:
                        st.caption("No strong role-category match was found.")

                with level_col:
                    st.markdown("**Career level**")
                    chosen_levels = []
                    if suggested_levels:
                        for level in suggested_levels:
                            if st.checkbox(level, key=f"v92_suggest_level_{level}"):
                                chosen_levels.append(level)
                    else:
                        st.caption("No strong career-level suggestion was found.")

                if titles:
                    with st.expander("Possible matching job titles (reference only)"):
                        st.write(" · ".join(titles))

                if st.button("Apply Selected Search Settings", type="primary", key="v92_apply_suggestions"):
                    if not chosen_categories and not chosen_levels and not chosen_keywords:
                        st.warning("Select at least one role category, career level, or keyword first.")
                    else:
                        st.session_state["pending_resume_search_settings"] = {
                            "categories": chosen_categories,
                            "levels": chosen_levels,
                            "keywords": chosen_keywords,
                        }
                        st.session_state["resume_advisor_open"] = False
                        st.rerun()
        else:
            st.error("The résumé could not be read. Try a TXT, PDF, or DOCX file with selectable text.")
    else:
        # Removing the upload clears only the résumé-derived helper state.
        if st.session_state.get("search_resume_signature"):
            st.session_state["search_resume_signature"] = ""
            st.session_state["search_resume_text"] = ""
            st.session_state["resume_suggestions"] = {}
            for key in list(st.session_state.keys()):
                if key.startswith(("v9_suggest_category_", "v92_suggest_category_", "v92_suggest_level_", "v92_suggest_keyword_")):
                    del st.session_state[key]

    if search_clicked:
        if not search_terms.strip() and not st.session_state["role_categories"]:
            st.warning("Enter a title, skill, or keyword, or select at least one role category.")
        elif not st.session_state["sources"]:
            st.warning("Select at least one source.")
        else:
            progress_status = st.empty()
            bar_col, timer_col = st.columns([12, 1], gap="small")
            progress_bar = bar_col.progress(0)
            timer_placeholder = timer_col.empty()

            search_started_at = time.perf_counter()

            # A background thread ticking this independently (tried and
            # measured) made searches take roughly 2x as long -- likely
            # contention with the main thread over Streamlit's internal
            # session/script-run locks, compounding across a search this
            # concurrent and long-running. Not worth it for a cosmetic
            # timer. Updating only here, from the same main-thread callback
            # the progress bar already safely uses, costs nothing extra --
            # the tradeoff is the timer only advances when a task finishes,
            # so it can sit still during one long-running task instead of
            # ticking every second.
            def _update_search_progress(phase: str, completed: int, total: int, current_task: str):
                fraction = completed / total if total else 0
                progress_bar.progress(min(fraction, 1.0))
                progress_status.markdown(f"**Searching {phase}** — {completed}/{total} — _{current_task}_")
                timer_placeholder.markdown(f"`{time.perf_counter() - search_started_at:.1f}s`")

            jobs, warnings, search_diagnostics = _search_jobs(
                search_terms=search_terms,
                location=location,
                distance_miles=100 if location.strip().lower() == "remote" else distance_miles,
                selected_paths=st.session_state["role_categories"],
                selected_keywords=st.session_state.get("search_keywords", []),
                selected_companies=st.session_state["companies"],
                sources=st.session_state["sources"],
                progress_callback=_update_search_progress,
            )
            _post_phase_seconds = dict(search_diagnostics.get("phase_seconds", {}))

            _post_started = time.perf_counter()
            jobs = _filter_jobs(jobs, date_choice, st.session_state["levels"], salary_floor, arrangements, employment_types)
            # Same terms _search_jobs already filtered titles by; used here for
            # the match score and its explanation.
            relevance_terms = _title_relevance_terms(
                search_terms, st.session_state["role_categories"], st.session_state.get("search_keywords", []),
            )
            _post_phase_seconds["filter_jobs"] = time.perf_counter() - _post_started

            _post_started = time.perf_counter()
            tracked_jobs, newly_seen = merge_jobs_with_tracker(jobs)
            _post_phase_seconds["merge_tracker"] = time.perf_counter() - _post_started

            _post_started = time.perf_counter()
            df = _sort_jobs(pd.DataFrame(tracked_jobs), st.session_state.get("search_keywords", []), relevance_terms, search_terms)
            _post_phase_seconds["sort_jobs"] = time.perf_counter() - _post_started

            _post_started = time.perf_counter()
            _save_results(df, {
                "newly_seen": newly_seen, "warnings": warnings,
                "search_keywords": st.session_state.get("search_keywords", []),
                "relevance_terms": relevance_terms,
                "search_terms": search_terms,
            })
            _post_phase_seconds["save_results"] = time.perf_counter() - _post_started

            search_diagnostics["phase_seconds"] = _post_phase_seconds
            st.session_state["v8_last_search_diagnostics"] = search_diagnostics
            st.session_state["v8_last_search_seconds"] = time.perf_counter() - search_started_at
            st.session_state["search_performed"] = True
            st.session_state["selected_search_job_id"] = None
            st.session_state["selected_search_job"] = None
            st.session_state["v8_results_page"] = 1
            progress_status.empty()
            progress_bar.empty()
            timer_placeholder.empty()
            if warnings:
                with st.expander("Search warnings"):
                    for warning in warnings:
                        st.warning(warning)

    df = st.session_state.get("search_results_df", pd.DataFrame())
    if not st.session_state.get("search_performed", False):
        st.info("Choose your search criteria, then click Search Jobs. No jobs are loaded before you search.")
    elif df is None or df.empty:
        st.info("No jobs matched this search. Try broadening a filter or role category.")
    else:
        elapsed = st.session_state.get("v8_last_search_seconds")
        elapsed_text = f" · found in {elapsed:.1f}s" if elapsed is not None else ""
        st.markdown(f"### {len(df)} jobs{elapsed_text}")
        diag = st.session_state.get("v8_last_search_diagnostics")
        if diag and diag.get("live_geocode_calls"):
            st.caption(
                f"Live geocoding: {diag['live_geocode_calls']} calls "
                f"({diag.get('live_geocode_distinct', diag['live_geocode_calls'])} distinct locations) "
                f"— {diag['live_geocode_seconds']:.1f}s total"
            )
        phase_seconds = (diag or {}).get("phase_seconds") or {}
        if phase_seconds:
            phase_labels = {
                "adzuna_fetch": "Adzuna fetch",
                "connector_fetch": "Company connector fetch",
                "filter_dedup": "Title filter + dedup",
                "location_filter": "Location filter",
                "merge": "Cross-source merge",
                "filter_jobs": "Post-filter",
                "merge_tracker": "Tracker merge",
                "sort_jobs": "Sort",
                "save_results": "Save results",
            }
            breakdown = " · ".join(
                f"{phase_labels.get(name, name)}: {seconds:.1f}s"
                for name, seconds in phase_seconds.items()
                if seconds >= 0.05
            )
            if breakdown:
                st.caption(f"Timing breakdown — {breakdown}")
        st.markdown('<div class="focus-note">Select a row to open a concise match brief.</div>', unsafe_allow_html=True)
        left, right = st.columns([2, 1], gap="large")
        with left:
            page_size = 25
            total_pages = max(1, (len(df) + page_size - 1) // page_size)
            current_page = min(int(st.session_state.get("v8_results_page", 1)), total_pages)
            nav1, nav2, nav3 = st.columns([1, 2, 1])
            with nav1:
                if st.button("Previous", disabled=current_page <= 1, width="stretch", key="results_prev"):
                    st.session_state["v8_results_page"] = current_page - 1
                    st.rerun()
            with nav2:
                st.markdown(f'<div style="text-align:center;color:#667085;padding:.65rem 0;font-size:.86rem;">Page {current_page} of {total_pages}</div>', unsafe_allow_html=True)
            with nav3:
                if st.button("Next", disabled=current_page >= total_pages, width="stretch", key="results_next"):
                    st.session_state["v8_results_page"] = current_page + 1
                    st.rerun()
            start_row = (current_page - 1) * page_size
            visible = df.iloc[start_row:start_row + page_size]

            # Native Streamlit data grid instead of a hand-built st.columns()
            # table -- guarantees correct alignment/borders/column widths
            # without any custom CSS, and its own row-selection replaces the
            # previous per-row title button.
            display_records = visible.to_dict("records")
            display_df = pd.DataFrame({
                "Score": [int(r.get("match_score") or 0) for r in display_records],
                "Job Title": [str(r.get("title") or "Untitled job") for r in display_records],
                "Company": [str(r.get("company") or "") for r in display_records],
                "Location": [_display_location(r) for r in display_records],
                "Salary": [_salary_label_table(r) for r in display_records],
                "Posted": [
                    _friendly_posted(r.get("date_posted") or r.get("posted_date") or r.get("created"))
                    for r in display_records
                ],
                # Last so it never pushes Salary/Posted off-screen; the full
                # reason also shows in the Match brief when a row is selected.
                "Why it matches": [str(r.get("match_reason") or "") for r in display_records],
            })

            # A bare "Adzuna" source means no matching direct-company posting
            # was found for it (see _merge_adzuna_with_connectors) -- every
            # other source value (a connector alone, or "<connector> +
            # Adzuna") carries a direct company apply link. Tinting the row
            # lets the source be scanned at a glance without adding a column.
            row_is_direct = [str(r.get("source") or "").strip() != "Adzuna" for r in display_records]

            def _source_row_style(row: pd.Series) -> list[str]:
                color = "#eaf2ff" if row_is_direct[row.name] else "#fff7e6"
                return [f"background-color: {color}"] * len(row)

            styled_df = display_df.style.apply(_source_row_style, axis=1).set_properties(
                subset=["Salary"], **{"color": "#157347", "font-weight": "700"}
            )
            st.caption("🟦 Direct company career site · 🟨 Adzuna only")

            event = st.dataframe(
                styled_df,
                width="stretch",
                hide_index=True,
                on_select="rerun",
                # Cell-selection (rather than row-selection) is used
                # deliberately: row-selection mode always renders its own
                # checkbox column and only the checkbox actually sets the
                # selection, clicking elsewhere in the row does not. Cell
                # selection has no checkbox at all, and clicking any cell in a
                # row -- including the job title -- selects it.
                selection_mode="single-cell",
                key="results_grid",
                row_height=48,
                column_config={
                    # Explicit pixel widths (rather than the "small"/"medium"/
                    # "large" presets) so all 5 columns fit without an internal
                    # horizontal scrollbar hiding Salary/Posted by default.
                    "Score": st.column_config.NumberColumn(
                        "Score", width=60,
                        help="2 points per search/role term in the title (4 for words you typed in the search box), plus 3 per approved keyword in the title and 1 per keyword elsewhere in the posting.",
                    ),
                    "Job Title": st.column_config.TextColumn("Job Title", width=230),
                    "Why it matches": st.column_config.TextColumn("Why it matches", width=220),
                    "Company": st.column_config.TextColumn("Company", width=130),
                    "Location": st.column_config.TextColumn("Location", width=170),
                    "Salary": st.column_config.TextColumn("Salary", width=90, alignment="center"),
                    "Posted": st.column_config.TextColumn("Posted", width=80, alignment="right"),
                },
            )

            selected_cells = list(event["selection"]["cells"]) if event else []
            if selected_cells:
                position = selected_cells[0][0]
                idx = visible.index[position]
                row = df.loc[idx].to_dict()
                job_id = row.get("job_id")
                if job_id is None or pd.isna(job_id) or not str(job_id).strip():
                    job_id = row.get("apply_link")
                raw_key = str(job_id or f"row-{idx}")
                if raw_key != st.session_state.get("selected_search_job_id"):
                    selected_row = _enrich_job_salary(row.copy())
                    selected_row["display_rank"] = start_row + position + 1
                    st.session_state["selected_search_job_id"] = raw_key
                    st.session_state["selected_search_job"] = selected_row
                    for field, value in selected_row.items():
                        if field in df.columns:
                            df.at[idx, field] = value
                        elif field == "salary_enriched_ranges":
                            df[field] = df.get(field, pd.Series([None] * len(df), index=df.index, dtype=object))
                            df.at[idx, field] = value
                    _save_results(df, st.session_state.get("search_results_meta", {}))

            buttons = st.columns([1, 1, 2])
            with buttons[0]:
                st.download_button("Excel", to_excel_bytes(df, sheet_name="Jobs"), "semiconductor_jobs.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch")
            with buttons[1]:
                st.download_button("CSV", df.to_csv(index=False).encode("utf-8"), "semiconductor_jobs.csv", "text/csv", width="stretch")
            with buttons[2]:
                if st.button("Clear results", width="stretch"):
                    clear_last_search()
                    st.session_state.pop("search_results_df", None)
                    st.session_state.pop("search_results_meta", None)
                    st.session_state.pop("selected_search_job_id", None)
                    st.session_state.pop("selected_search_job", None)
                    st.session_state.pop("v8_last_search_seconds", None)
                    st.session_state.pop("v8_last_search_diagnostics", None)
                    st.session_state["search_performed"] = False
                    st.rerun()

        with right:
            selected_job_id = st.session_state.get("selected_search_job_id")
            selected_idx = None
            row = st.session_state.get("selected_search_job")
            if selected_job_id:
                for candidate_idx, candidate in df.iterrows():
                    candidate_key = str(candidate.get("job_id") or candidate.get("apply_link") or f"row-{candidate_idx}")
                    if candidate_key == selected_job_id:
                        selected_idx = candidate_idx
                        if row is None:
                            row = candidate.to_dict()
                        break
            if row is not None:
                active_keywords = st.session_state.get("search_keywords", [])
                matched_keywords = row.get("matched_keywords", [])
                if isinstance(matched_keywords, str):
                    matched_keywords = [part.strip() for part in matched_keywords.split(",") if part.strip()]
                title_hits, body_hits, missing = _keyword_match_breakdown(row, active_keywords)
                rank = int(row.get("display_rank") or ((df.index.get_loc(selected_idx) + 1) if selected_idx is not None else 0))
                score = int(row.get("match_score", row.get("keyword_match_score", 0)) or 0)
                with st.container(border=True):
                    st.markdown(f'<div class="details-title">{row.get("title", "")}</div>', unsafe_allow_html=True)
                    st.markdown(f'<div class="details-meta">{row.get("company", "")} · {_display_location(row)}</div>', unsafe_allow_html=True)

                    m1, m2, m3 = st.columns(3)
                    m1.caption("Rank")
                    m1.markdown(f"**#{rank} of {len(df)}**")
                    m2.caption("Match score")
                    m2.markdown(f"**{score} points**")
                    m3.caption("Posted")
                    m3.markdown(f"**{_friendly_posted(row.get('date_posted') or row.get('posted_date') or row.get('created'))}**")

                    st.markdown("**Smart summary**")
                    st.write(_smart_job_summary(row, matched_keywords))

                    if row.get("match_reason"):
                        st.markdown("**Why it ranks here**")
                        st.caption(str(row.get("match_reason")))
                    if title_hits or body_hits:
                        if title_hits:
                            st.caption("Title matches: " + ", ".join(title_hits[:5]))
                        if body_hits:
                            st.caption("Posting matches: " + ", ".join(body_hits[:6]))
                    if missing:
                        st.caption("Approved keywords not found in the posting text: " + ", ".join(missing[:4]))

                    facts1, facts2 = st.columns(2)
                    facts1.caption("Salary")
                    facts1.markdown(f"**{_salary_label(row)}**")
                    facts2.caption("Arrangement")
                    facts2.markdown(f"**{row.get('work_arrangement') or _work_arrangement(row)}**")

                    status = str(row.get("status", "New"))
                    new_status = st.selectbox("Tracker status", STATUSES, index=STATUSES.index(status) if status in STATUSES else 0, key=f"v8_status_{row.get('job_id','')}")
                    if new_status != status:
                        update_job_status(str(row.get("job_id", "")), new_status)
                        if selected_idx is not None:
                            df.loc[selected_idx, "status"] = new_status
                        _save_results(df, st.session_state.get("search_results_meta", {}))
                        st.rerun()

                    action1, action2 = st.columns(2)
                    with action1:
                        link = str(row.get("apply_link", "") or "")
                        if link:
                            st.link_button("Apply", link, type="primary", width="stretch")
                        else:
                            st.button("Apply unavailable", disabled=True, width="stretch")
                    with action2:
                        def _open_smart_apply(job_row=row) -> None:
                            st.session_state["smart_apply_job"] = job_row
                            # A package built for a different job must not
                            # linger and look like it belongs to this one.
                            st.session_state.pop("smart_apply_package", None)
                            st.session_state.pop("smart_apply_package_job_id", None)

                        st.button(
                            "Smart Apply", width="stretch",
                            key=f"v8_smart_{row.get('job_id','')}",
                            on_click=_open_smart_apply,
                        )
                    # Programmatically jumping straight to the Smart Apply
                    # tab was tried and dropped -- see BUG_REPORT_streamlit_
                    # tabs.md. This confirmation is the reliable substitute:
                    # it shows as long as this job is the one queued for
                    # Smart Apply, prompting a manual (proven-reliable) tab
                    # click instead of an automatic one.
                    if str(st.session_state.get("smart_apply_job", {}).get("job_id", "")) == str(row.get("job_id", "")):
                        st.success("Ready for Smart Apply — open the Smart Apply tab above to continue.")
            else:
                with st.container(border=True):
                    st.markdown('<div class="details-title">Match brief</div>', unsafe_allow_html=True)
                    st.markdown('<div class="details-meta">Select a job title to see its rank, fit signals, and a synthesized summary.</div>', unsafe_allow_html=True)

with smart_tab:
    st.markdown("### Smart Apply")
    st.caption("AI starts only after you choose a job. It never changes search results or ranking.")

    if st.session_state.get("smart_apply_resume"):
        st.caption("Using the résumé from Job Search. Upload a different file below to replace it, or edit the text directly.")
    replacement_resume = st.file_uploader("Replace résumé (optional)", type=["txt", "pdf", "docx"], key="v8_resume_upload")
    if replacement_resume is not None:
        try:
            resume_bytes = replacement_resume.getvalue()
        except AttributeError:
            replacement_resume.seek(0)
            resume_bytes = replacement_resume.read()
            replacement_resume.seek(0)
        new_signature = hashlib.sha256(resume_bytes).hexdigest()
        if new_signature != st.session_state.get("active_resume_signature", ""):
            extracted = extract_resume_text(replacement_resume)
            if extracted:
                st.session_state["active_resume_signature"] = new_signature
                st.session_state["smart_apply_resume"] = extracted

    # The text area's own widget state (key "v8_resume_text") ignores a new
    # value= after its first render, same as every other keyed widget in
    # this app -- so it's force-synced to the shared résumé only when a
    # genuinely new file was uploaded (signature changed), identified by
    # comparing against the signature last synced. This is what makes a
    # résumé uploaded in Job Search actually show up here, while still
    # letting a user freely edit this box afterward without every rerun
    # silently overwriting their edits.
    if st.session_state.get("v8_resume_text_signature") != st.session_state.get("active_resume_signature", ""):
        st.session_state["v8_resume_text"] = st.session_state.get("smart_apply_resume", "")
        st.session_state["v8_resume_text_signature"] = st.session_state.get("active_resume_signature", "")

    resume_text = st.text_area("Résumé text", height=220, key="v8_resume_text")
    st.session_state["smart_apply_resume"] = resume_text

    selected_job = st.session_state.get("smart_apply_job")
    if selected_job:
        st.markdown(f"#### {selected_job.get('title','')} — {selected_job.get('company','')}")
        job_meta = " · ".join(
            part for part in [_display_location(selected_job), _salary_label(selected_job)] if part and part != "Not listed"
        )
        if job_meta:
            st.caption(job_meta)
        apply_link = str(selected_job.get("apply_link", "") or "")
        _job_key = safe_filename(str(selected_job.get("job_id") or selected_job.get("apply_link") or "unknown"))
        if apply_link:
            st.link_button("Open the original posting", apply_link, width="content", key=f"v8_smart_apply_link_{_job_key}")

        # This button previously gave zero feedback while the package was
        # being built, so a slow build looked identical to a dead click --
        # a plausible way to end up clicking twice and racing two reruns of
        # the same script against each other. The spinner alone should
        # remove the temptation to click again; the try/except is there so
        # that *if* something does still go wrong, the real exception shows
        # up right here instead of only (maybe) in the terminal.
        #
        # Explicit key (job-id based), where before there was none: without
        # one, Streamlit auto-derives this button's identity partly from its
        # position among the *other* widgets rendered above it in this same
        # tab body (the résumé caption, uploader, apply-link button -- all
        # conditional). Revisiting the same job a second time can render a
        # different mix of those conditional elements than the first visit
        # did, which can shift this button's inferred identity across runs.
        # A stable, explicit key removes that ambiguity entirely.
        build_col1, build_col2 = st.columns(2)
        with build_col1:
            standard_clicked = st.button(
                "Build Standard Package", type="primary", key=f"v8_build_package_{_job_key}", width="stretch",
            )
        with build_col2:
            # Separate, explicit option -- does not touch or fall back to
            # the deterministic package. A Gemini failure shows its own
            # clear error; it never silently substitutes the standard
            # letter, which would make a template result look like an
            # AI-reviewed one.
            ai_clicked = st.button(
                "Build AI Package — Gemini", key=f"v8_build_ai_package_{_job_key}", width="stretch",
            )

        if standard_clicked:
            if not resume_text.strip():
                st.warning("Upload or paste your résumé first.")
            else:
                try:
                    with st.spinner("Building your Smart Apply package..."):
                        st.session_state["smart_apply_package"] = build_smart_apply_package(selected_job, resume_text)
                        st.session_state["smart_apply_package_job_id"] = selected_job.get("job_id")
                except Exception as exc:
                    st.error("Building the Smart Apply package failed. Details below.")
                    st.exception(exc)

        if ai_clicked:
            if not resume_text.strip():
                st.warning("Upload or paste your résumé first.")
            else:
                with st.spinner("Analyzing your fit and writing your cover letter with Gemini..."):
                    outcome = generate_ai_cover_letter(resume_text, selected_job, get_current_user().user_id)
                st.session_state["ai_cover_letter_outcome"] = outcome
                st.session_state["ai_cover_letter_job_id"] = selected_job.get("job_id")

        # Kept in session_state, same pattern as the standard package below,
        # so it survives switching tabs and only shows for the job it was
        # actually built for.
        ai_outcome = st.session_state.get("ai_cover_letter_outcome")
        if ai_outcome is not None and st.session_state.get("ai_cover_letter_job_id") == selected_job.get("job_id"):
            st.markdown("#### AI Package — Gemini")
            if not ai_outcome.success:
                st.error(ai_outcome.error_message or "Gemini couldn't generate a letter right now.")
                st.caption("Use \"Build Standard Package\" above instead.")
            else:
                ai_result = ai_outcome.result
                st.metric("Quality score", f"{ai_result.overall_score}/100")
                if ai_result.fit_analysis.recommended_positioning:
                    st.markdown("**Why this looks like a fit**")
                    st.write(ai_result.fit_analysis.recommended_positioning)
                fit_col1, fit_col2 = st.columns(2)
                with fit_col1:
                    st.markdown("**Strong matches**")
                    for item in ai_result.fit_analysis.strong_matches + ai_result.fit_analysis.transferable_matches:
                        st.markdown(f"- {item}")
                with fit_col2:
                    st.markdown("**Gaps**")
                    if ai_result.fit_analysis.gaps:
                        for item in ai_result.fit_analysis.gaps:
                            st.markdown(f"- {item}")
                    else:
                        st.caption("No major gaps identified.")
                st.markdown("**Cover Letter**")
                st.text_area(
                    "AI cover letter draft", value=ai_result.cover_letter, height=300,
                    key=f"v8_ai_cover_letter_{_job_key}",
                )
                if ai_outcome.warnings:
                    with st.expander("Warnings"):
                        for w in ai_outcome.warnings:
                            st.caption(f"⚠️ {w}")
                ai_filename = safe_filename(f"{selected_job.get('company','')}_{selected_job.get('title','')}_ai")
                st.download_button(
                    "Download AI cover letter", ai_result.cover_letter.encode("utf-8"),
                    f"{ai_filename}_cover_letter.txt", "text/plain", key=f"v8_dl_ai_cover_{_job_key}",
                )

        # Kept in session_state (not a local variable) so the built package
        # survives switching tabs and coming back, instead of vanishing and
        # forcing a rebuild -- and only shown if it was actually built for
        # *this* job, not left over from a previously selected one.
        package = st.session_state.get("smart_apply_package")
        if package is not None and st.session_state.get("smart_apply_package_job_id") == selected_job.get("job_id"):
            st.markdown("#### Job Match Analysis")
            if package.match_score is None:
                st.caption("Not enough recognized skill terms in this posting to compute a score.")
            else:
                st.progress(package.match_score / 100, text=f"{package.match_score}/100 keyword overlap")
            match_col1, match_col2 = st.columns(2)
            with match_col1:
                st.markdown("**Strengths (matched skills)**")
                if package.keywords_to_emphasize:
                    for item in package.keywords_to_emphasize:
                        st.markdown(f"- {item}")
                else:
                    st.caption("No verified overlapping keywords detected.")
            with match_col2:
                st.markdown("**Missing skills (in posting, not in résumé)**")
                if package.possible_gaps:
                    for item in package.possible_gaps:
                        st.markdown(f"- {item}")
                else:
                    st.caption("No major gaps detected from available text.")
            st.markdown("**Why this looks like a good fit**")
            st.write(package.tailored_summary)

            st.markdown("#### Résumé Evidence")
            st.caption("The strongest lines from your résumé to lead with for this job.")
            for item in package.evidence_bullets:
                st.markdown(f"- {item}")

            st.markdown("#### Cover Letter")
            st.text_area("Cover letter draft", value=package.cover_letter, height=300, key=f"v8_cover_letter_{_job_key}")
            filename = safe_filename(f"{package.company}_{package.title}")
            d1, d2, d3 = st.columns(3)
            d1.download_button("Download TXT", smart_apply_text(package).encode("utf-8"), f"{filename}_smart_apply.txt", "text/plain", width="stretch", key=f"v8_dl_txt_{_job_key}")
            d2.download_button("Download DOCX", smart_apply_docx_bytes(package), f"{filename}_smart_apply.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", width="stretch", key=f"v8_dl_docx_{_job_key}")
            d3.download_button("Cover letter", package.cover_letter.encode("utf-8"), f"{filename}_cover_letter.txt", "text/plain", width="stretch", key=f"v8_dl_cover_{_job_key}")
    else:
        st.info("Choose a job in Job Search and click Smart Apply.")

with coach_tab:
    st.markdown("### Career Coach")
    st.page_link("pages/1_Interview_Coach.py", label="Open Interview Coach")
    phrase = st.text_input("Search phrase", value="product engineer semiconductor validation DFT reliability", key="v8_coach_phrase")
    coach_location = st.session_state.get("v8_location", "San Jose, CA")
    coach_companies = st.session_state.get("companies", DEFAULT_COMPANIES)
    for name, link in make_search_links(phrase, coach_location, coach_companies).items():
        st.markdown(f"- [{name}]({link})")
    with st.expander("Manual company career search links"):
        for name, link in make_google_site_search_links(phrase, coach_companies).items():
            st.markdown(f"- [{name}]({link})")

with tracker_tab:
    st.markdown("### Job Tracker")
    summary = tracker_summary()
    metrics = st.columns(7)
    for column, label in zip(metrics, ["Tracked", "New", "Saved", "Applied", "Interview", "Offer", "Rejected"]):
        key = "Total tracked" if label == "Tracked" else label
        column.metric(label, summary.get(key, 0))
    st.caption(f"{summary.get('New today', 0)} new job{'s' if summary.get('New today', 0) != 1 else ''} found today.")

    records = tracker_dataframe_records()
    if not records:
        st.info("No tracked jobs yet.")
    else:
        tracker_df = pd.DataFrame(records)
        # Older tracked entries predate the source/next_action/date_posted
        # fields, so those columns may not exist in the frame at all yet
        # (pandas only creates a column for keys present in at least one
        # record) -- fill them in so the columns always render instead of
        # silently disappearing until every entry happens to get refreshed
        # by a future search.
        for column in ["source", "next_action", "applied_date", "notes", "date_posted"]:
            if column not in tracker_df.columns:
                tracker_df[column] = ""
        # "New" defaults to hidden -- it's every job any search has ever
        # returned, whether or not you looked at it, so with even a modest
        # search history it drowns out the jobs you actually acted on.
        status_filter = st.multiselect("Show statuses", STATUSES, default=["Saved", "Applied", "Interview", "Offer", "Rejected"], key="v8_tracker_filter")
        if status_filter:
            tracker_df = tracker_df[tracker_df["status"].isin(status_filter)]
        tracker_df["Apply"] = tracker_df.get("apply_link", "")
        tracker_df["Salary"] = tracker_df.apply(lambda r: _salary_label_table(r.to_dict()), axis=1)
        tracker_df["Date Posted"] = tracker_df["date_posted"].apply(_friendly_posted)
        column_order = [
            "status", "company", "title", "location", "Date Posted", "applied_date",
            "Salary", "source", "next_action", "notes", "Apply",
        ]
        visible = [c for c in column_order if c in tracker_df.columns]
        edited = st.data_editor(
            tracker_df[visible],
            width="stretch",
            hide_index=True,
            column_config={
                "status": st.column_config.SelectboxColumn("Status", options=STATUSES, required=True),
                "company": st.column_config.TextColumn("Company"),
                "title": st.column_config.TextColumn("Job"),
                "location": st.column_config.TextColumn("Location"),
                "applied_date": st.column_config.TextColumn("Applied Date"),
                "source": st.column_config.TextColumn("Source"),
                "next_action": st.column_config.TextColumn("Next Action"),
                "notes": st.column_config.TextColumn("Notes"),
                "Apply": st.column_config.LinkColumn("Apply", display_text="Open"),
            },
            disabled=[c for c in visible if c not in ["status", "notes", "next_action"]],
            key="v8_tracker_editor",
        )
        for idx in edited.index:
            if idx in tracker_df.index:
                old = tracker_df.at[idx, "status"]
                new = edited.at[idx, "status"]
                old_notes = str(tracker_df.at[idx, "notes"] if "notes" in tracker_df else "")
                new_notes = str(edited.at[idx, "notes"] if "notes" in edited else old_notes)
                old_next_action = str(tracker_df.at[idx, "next_action"] if "next_action" in tracker_df else "")
                new_next_action = str(edited.at[idx, "next_action"] if "next_action" in edited else old_next_action)
                if new != old or new_notes != old_notes or new_next_action != old_next_action:
                    update_job_status(str(tracker_df.at[idx, "job_id"]), str(new), notes=new_notes, next_action=new_next_action)
                    st.rerun()
        t1, t2 = st.columns(2)
        t1.download_button("Download tracker Excel", to_excel_bytes(tracker_df[visible], sheet_name="Tracker"), "semiconductor_application_tracker.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch")
        t2.download_button("Download tracker CSV", tracker_df[visible].to_csv(index=False).encode("utf-8"), "semiconductor_application_tracker.csv", "text/csv", width="stretch")
