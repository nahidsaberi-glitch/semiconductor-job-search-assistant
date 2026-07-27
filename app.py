import pandas as pd
import streamlit as st

from config import TARGET_COMPANIES, CAREER_PATHS
from export.excel import to_excel_bytes
from job_sources.adzuna import search_adzuna, normalize_adzuna_job
from job_sources.queries import build_queries, make_search_links, make_google_site_search_links
from career_connectors.native import search_native_company, companies_with_native_connectors, should_search_company_query
from career_connectors.user_companies import save_user_company_url, load_user_company_connectors
from resume.parser import extract_resume_text
from resume.scorer import add_scores, has_excluded_keywords, is_bay_area
from resume.smart_apply import (
    build_smart_apply_package, smart_apply_text, smart_apply_docx_bytes, safe_filename
)
from utils.secrets import get_secret
from utils.parallel import run_parallel
from tracker.job_tracker import (
    STATUSES, merge_jobs_with_tracker, update_job_status, tracker_summary,
    tracker_dataframe_records
)
from tracker.search_cache import save_last_search, load_last_search, clear_last_search

# Company-name aliases used to keep results intuitive when a target company is selected.
# Example: selecting "Intel" should keep "Intel Corporation" and Adzuna rows whose
# company field is "Intel", but it should hide unrelated companies such as Omnivision.
COMPANY_ALIASES = {
    "Intel": ["intel", "intel corporation"],
    "AMD": ["amd", "advanced micro devices"],
    "NVIDIA": ["nvidia", "nvidia corp", "nvidia corporation"],
    "Apple": ["apple", "apple inc"],
    "KLA": ["kla", "kla corporation", "kla-tencor", "kla tencor"],
    "Applied Materials": ["applied materials", "amat"],
    "Lam Research": ["lam research", "lam"],
    "SiTime": ["sitime"],
    "Micron": ["micron", "micron technology"],
    "Texas Instruments": ["texas instruments", "texas instruments incorporated", "ti"],
    "Advantest": ["advantest"],
    "Teradyne": ["teradyne"],
    "Cadence": ["cadence", "cadence design systems"],
    "Synopsys": ["synopsys"],
    "Keysight": ["keysight", "keysight technologies"],
    "Cisco": ["cisco", "cisco systems"],
    "Marvell": ["marvell", "marvell technology"],
    "GlobalFoundries": ["globalfoundries", "global foundries"],
    "Qualcomm": ["qualcomm"],
    "Broadcom": ["broadcom"],
    "Western Digital": ["western digital", "sandisk", "wd"],
    "Seagate": ["seagate"],
    "Analog Devices": ["analog devices", "adi"],
    "Skyworks Solutions": ["skyworks", "skyworks solutions"],
    "Qorvo": ["qorvo"],
    "NXP Semiconductors": ["nxp", "nxp semiconductors"],
    "onsemi": ["onsemi", "on semiconductor"],
    "Infineon": ["infineon"],
    "Tower Semiconductor": ["tower semiconductor", "tower semi"],
    "TSMC": ["tsmc"],
    "ASML": ["asml"],
    "Bosch": ["bosch"],
    "Astera Labs": ["astera", "astera labs"],
    "Ayar Labs": ["ayar", "ayar labs"],
    "Rambus": ["rambus"],
}


def _normalize_company_name(value: str) -> str:
    return " ".join(str(value or "").lower().replace(".", " ").replace(",", " ").split())


def _selected_company_aliases(selected_companies: list[str]) -> set[str]:
    aliases = set()
    for company in selected_companies:
        aliases.add(_normalize_company_name(company))
        for alias in COMPANY_ALIASES.get(company, []):
            aliases.add(_normalize_company_name(alias))
    return {a for a in aliases if a}


def _apply_tracker_ranking(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize and sort by job-match score only."""
    df = df.copy()
    if "raw_score" not in df.columns:
        df["raw_score"] = pd.to_numeric(df.get("final_score", 0), errors="coerce").fillna(0)
    if "tracker_adjustment" in df.columns:
        old = pd.to_numeric(df["tracker_adjustment"], errors="coerce").fillna(0)
        df["raw_score"] = (pd.to_numeric(df["raw_score"], errors="coerce").fillna(0) - old).clip(lower=0)
    df["tracker_adjustment"] = 0
    df["raw_score"] = pd.to_numeric(df["raw_score"], errors="coerce").fillna(0).clip(lower=0)
    maximum = float(df["raw_score"].max() or 0)
    df["final_score"] = ((df["raw_score"] / maximum * 100).round().astype(int) if maximum > 0 else 0)
    return df.sort_values(["final_score", "raw_score"], ascending=False, kind="stable")


def _filter_results_by_status(df: pd.DataFrame, show_applied: bool, show_rejected: bool) -> pd.DataFrame:
    filtered = df.copy()
    if not show_applied and "status" in filtered.columns:
        filtered = filtered[filtered["status"] != "Applied"]
    if not show_rejected and "status" in filtered.columns:
        filtered = filtered[filtered["status"] != "Rejected"]
    return filtered


def _results_column_config() -> dict:
    return {
        "final_score": st.column_config.NumberColumn("Score", help="Normalized score; top result is 100."),
        "status": st.column_config.SelectboxColumn("Status", options=STATUSES, required=True),
        "is_new_today": st.column_config.TextColumn("New today", width="small"),
        "company": st.column_config.TextColumn("Company", width="medium"),
        "location": st.column_config.TextColumn("Location", width="medium"),
        "work_mode": st.column_config.TextColumn("Work mode", width="small"),
        "bay_area_match": st.column_config.TextColumn("Bay Area", width="small"),
        "source": st.column_config.TextColumn("Source", width="medium"),
        "raw_score": st.column_config.NumberColumn("Raw score", help="Unnormalized score used for sorting."),
        "role_relevance_adjustment": st.column_config.NumberColumn("Role relevance"),
        "apply": st.column_config.LinkColumn("Apply", display_text="🔗 Apply", width="small"),
        "title": st.column_config.TextColumn("Title", width="large"),
        "matched_keywords": st.column_config.TextColumn("Matched keywords", width="medium"),
        "score_explanation": st.column_config.TextColumn("Why this score", width="large"),
    }


def _process_status_edits(edited_df: pd.DataFrame, full_df: pd.DataFrame) -> tuple[pd.DataFrame, bool]:
    """Persist status changes from the results editor and re-rank when needed."""
    changed = False
    full_df = full_df.copy()
    for idx in edited_df.index:
        if idx not in full_df.index:
            continue
        old_status = full_df.at[idx, "status"]
        new_status = edited_df.at[idx, "status"]
        if new_status == old_status or new_status not in STATUSES:
            continue
        update_job_status(full_df.at[idx, "job_id"], new_status)
        full_df.at[idx, "status"] = new_status
        changed = True
    return full_df, changed


def _process_tracker_status_edits(edited_df: pd.DataFrame, full_df: pd.DataFrame) -> bool:
    """Persist status changes from the tracker editor."""
    changed = False
    for idx in edited_df.index:
        if idx not in full_df.index:
            continue
        old_status = full_df.at[idx, "status"]
        new_status = edited_df.at[idx, "status"]
        if new_status == old_status or new_status not in STATUSES:
            continue
        update_job_status(full_df.at[idx, "job_id"], new_status)
        changed = True
    return changed



STATUS_UI = {
    "New": ("🟢", "New Jobs", "new-jobs"),
    "Saved": ("🔵", "Saved Jobs", "saved-jobs"),
    "Applied": ("🟠", "Applied Jobs", "applied-jobs"),
    "Interview": ("🟣", "Interview Jobs", "interview-jobs"),
    "Offer": ("🎉", "Offers", "offer-jobs"),
    "Rejected": ("🔴", "Rejected Jobs", "rejected-jobs"),
}


def _save_current_search(df: pd.DataFrame, meta: dict | None = None) -> None:
    save_last_search(df.to_dict("records"), meta or {})


def _restore_current_search() -> None:
    if st.session_state.get("search_results_df") is not None:
        return
    rows, meta = load_last_search()
    if rows:
        merged, _ = merge_jobs_with_tracker(rows)
        st.session_state["search_results_df"] = _apply_tracker_ranking(pd.DataFrame(merged))
        st.session_state["search_results_meta"] = meta


def _status_cards(counts: dict[str, int]) -> None:
    cards = []
    for status in STATUSES:
        icon, label, anchor = STATUS_UI[status]
        cards.append(f'''<a href="#{anchor}" style="text-decoration:none;color:inherit;display:block;flex:1 1 145px;min-width:145px;border:1px solid rgba(128,128,128,.35);border-radius:12px;padding:12px 14px;background:rgba(128,128,128,.06)"><div style="font-weight:700">{icon} {label}</div><div style="font-size:1.55rem;font-weight:800">{int(counts.get(status,0))}</div></a>''')
    st.markdown('<div style="display:flex;gap:10px;flex-wrap:wrap;margin:8px 0 18px 0">'+''.join(cards)+'</div>', unsafe_allow_html=True)


def _combine_current_and_tracked(current: pd.DataFrame) -> pd.DataFrame:
    records = {str(r.get("job_id")): dict(r) for r in current.to_dict("records") if r.get("job_id")}
    for r in tracker_dataframe_records():
        jid = str(r.get("job_id", ""))
        if not jid:
            continue
        if jid in records:
            records[jid]["status"] = r.get("status", records[jid].get("status", "New"))
            records[jid]["notes"] = r.get("notes", records[jid].get("notes", ""))
        else:
            old = dict(r)
            old.setdefault("final_score", None)
            old.setdefault("raw_score", None)
            old.setdefault("matched_keywords", "")
            old.setdefault("work_mode", "Not specified")
            old.setdefault("bay_area_match", "")
            old.setdefault("is_new_today", "No")
            old.setdefault("description", "")
            records[jid] = old
    if not records:
        return pd.DataFrame()
    df = pd.DataFrame(list(records.values()))
    df["_sort"] = pd.to_numeric(df.get("final_score"), errors="coerce").fillna(-1)
    return df.sort_values("_sort", ascending=False, kind="stable").drop(columns="_sort")


def _columns(df: pd.DataFrame, advanced: bool) -> list[str]:
    basic = ["final_score","status","is_new_today","company","title","location","apply","work_mode","bay_area_match","source","matched_keywords"]
    detailed = ["final_score","raw_score","base_match_score","company_boost","preference_bonus","role_relevance_adjustment","status","is_new_today","company","title","location","apply","work_mode","bay_area_match","source","source_query","matched_keywords","missing_keywords","score_explanation","notes","job_id"]
    return [c for c in (detailed if advanced else basic) if c in df.columns]


def _change_status(job_id: str, status: str) -> None:
    update_job_status(job_id, status)
    current = st.session_state.get("search_results_df")
    if current is not None and not current.empty and "job_id" in current.columns:
        current = current.copy()
        current.loc[current["job_id"].astype(str) == str(job_id), "status"] = status
        st.session_state["search_results_df"] = current
        _save_current_search(current, st.session_state.get("search_results_meta", {}))


def _status_table(frame: pd.DataFrame, status: str, advanced: bool, expanded: bool) -> bool:
    icon, label, anchor = STATUS_UI[status]
    st.markdown(f'<div id="{anchor}"></div>', unsafe_allow_html=True)
    with st.expander(f"{icon} {label} ({len(frame)})", expanded=expanded):
        if status == "Interview":
            st.page_link("pages/1_Interview_Coach.py", label="🎤 Open Interview Coach")
        if frame.empty:
            st.info(f"No {status.lower()} jobs.")
            return False
        work = frame.copy()
        work["apply"] = work.get("apply_link", "")
        cols = _columns(work, advanced)
        edited = st.data_editor(work[cols].copy(), use_container_width=True, hide_index=True,
            column_config=_results_column_config(), disabled=[c for c in cols if c != "status"],
            key=f"status_editor_{status.lower()}")
        changed = False
        for idx in edited.index:
            if idx in work.index:
                before, after = str(work.at[idx,"status"]), str(edited.at[idx,"status"])
                if after != before and after in STATUSES:
                    _change_status(str(work.at[idx,"job_id"]), after)
                    changed = True
        export = work.drop(columns=["apply"], errors="ignore")
        a,b = st.columns(2)
        with a:
            st.download_button(f"Download {status} Excel", to_excel_bytes(export, sheet_name=status[:31]), f"{status.lower()}_jobs.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key=f"xlsx_{status}")
        with b:
            st.download_button(f"Download {status} CSV", export.to_csv(index=False).encode("utf-8"), f"{status.lower()}_jobs.csv", "text/csv", key=f"csv_{status}")
        return changed

def matches_selected_company(job: dict, selected_companies: list[str]) -> bool:
    """Return True when a job belongs to one of the selected target companies.

    This is intentionally applied to Adzuna results too. If the user selects Intel,
    they expect Intel-only results, not every Adzuna job that matched the keywords.
    Native/direct connector rows are already tied to the selected company, but this
    extra check also protects against noisy provider results.
    """
    if not selected_companies:
        return True

    company_text = _normalize_company_name(job.get("company", ""))
    title_text = _normalize_company_name(job.get("title", ""))
    description_text = _normalize_company_name(job.get("description", ""))
    source_query_text = _normalize_company_name(job.get("source_query", ""))
    aliases = _selected_company_aliases(selected_companies)

    # Direct career-search placeholder rows often have the target company in the
    # source_query/title, even if the company field is sparse. Real ATS rows should
    # match in the company field first.
    return any(
        alias == company_text
        or alias in company_text
        or company_text in alias
        or alias in source_query_text
        or alias in title_text[:80]
        or alias in description_text[:200]
        for alias in aliases
    )

USER_COMPANY_CONNECTORS = load_user_company_connectors()
ALL_COMPANY_OPTIONS = sorted(set(TARGET_COMPANIES) | set(USER_COMPANY_CONNECTORS))

st.set_page_config(page_title="Semiconductor Career Assistant", page_icon="🔎", layout="wide")

st.title("🔎 Semiconductor Career Assistant")
st.caption("Version 5.0 — Personalized ranking preferences + direct company career search. No SerpAPI needed.")

_restore_current_search()

with st.sidebar:
    st.header("Search Setup")
    location = st.text_input("Location", value="San Jose, CA")

    selected_paths = st.multiselect(
        "Career paths",
        options=list(CAREER_PATHS.keys()),
        default=[
            "DFT / Test Engineering",
            "Product Engineering",
            "Validation Engineering",
            "Reliability Engineering",
            "Manufacturing / NPI"
        ]
    )

    default_companies = [
        "Intel", "AMD", "NVIDIA", "Apple", "KLA", "Applied Materials",
        "Lam Research", "SiTime", "Micron", "Texas Instruments",
        "Advantest", "Teradyne", "Cadence", "Synopsys", "Keysight"
    ]
    default_companies = [c for c in default_companies if c in ALL_COMPANY_OPTIONS]

    # Apply a newly added company before the multiselect widget is created.
    # Streamlit does not allow changing a widget's session-state value after
    # that widget has already been instantiated in the same run.
    pending_company = st.session_state.pop("pending_added_company", None)
    if pending_company:
        existing_selection = list(
            st.session_state.get("target_companies", default_companies)
        )
        if pending_company not in existing_selection:
            existing_selection.append(pending_company)
        st.session_state["target_companies"] = existing_selection

    selected_companies = st.multiselect(
        "Target companies",
        options=ALL_COMPANY_OPTIONS,
        default=default_companies,
        key="target_companies",
    )

    with st.expander("Add a company career URL"):
        company_career_url = st.text_input(
            "Company career-page URL",
            placeholder="https://company.com/careers",
            help=(
                "Paste the official career page. The app detects Workday, "
                "Greenhouse, or Lever when possible; otherwise it adds the "
                "official page as a direct search link."
            ),
            key="new_company_career_url",
        )
        if st.button("Add to direct search", key="add_company_url"):
            try:
                added_name, added_config = save_user_company_url(company_career_url)
                # Store the requested selection under a different key. On the
                # next rerun it is applied before the multiselect is created.
                st.session_state["pending_added_company"] = added_name
                st.success(f"Added {added_name} to direct company search.")
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))

        if USER_COMPANY_CONNECTORS:
            st.caption(
                "Added companies: " + ", ".join(sorted(USER_COMPANY_CONNECTORS))
            )

    custom_keywords = st.text_area(
        "Custom keywords",
        value="scan, ATPG, MBIST, JTAG, wafer sort, ATE, Python, JMP, SQL",
        help="Add keywords separated by commas or new lines."
    )

    exclude_keywords = st.text_area(
        "Exclude keywords",
        value="intern, internship, manager, director",
        help="Jobs containing these words will be removed."
    )

    st.subheader("Sources")
    use_adzuna = st.checkbox("Search Adzuna", value=True)
    use_company_sites = st.checkbox("Search official company career feeds (native connectors)", value=True)

    st.subheader("Filters")
    bay_area_only = st.checkbox("Bay Area only", value=False)
    remote_only = st.checkbox("Remote only", value=False)
    hybrid_only = st.checkbox("Hybrid only", value=False)

    st.subheader("Ranking Preferences")
    st.caption("Choose what should rise to the top. These are ranking boosts, not hard filters.")
    prefer_bay_area_first = st.checkbox("Bay Area first", value=True)
    location_weight = st.select_slider(
        "Bay Area/location weight",
        options=["Low", "Medium", "High"],
        value="Medium",
        help="High strongly pushes Bay Area and California jobs above international roles."
    )
    prefer_intel_experience = st.checkbox("Intel experience weighting", value=True)
    prefer_dft_test_product = st.checkbox("DFT/Test/Product Engineering boost", value=True)
    prefer_python_jmp_sql = st.checkbox("Python/JMP/SQL boost", value=True)
    target_levels = st.multiselect(
        "🎯 Target Career Level",
        [
            "Engineer",
            "Senior Engineer",
            "Staff Engineer",
            "Principal Engineer",
            "Director / Manager",
        ],
        default=["Engineer", "Senior Engineer"],
        help="Adjusts ranking only. It does not hide jobs."
    )
    prefer_recent_postings = st.checkbox("Recent postings ranked higher, if date is available", value=False)
    prefer_direct_company_jobs = st.checkbox("Official company jobs first", value=True)
    advanced_results_view = st.checkbox(
        "Advanced results view",
        value=False,
        help="Show raw score, boosts, missing keywords, and score explanation columns."
    )

    st.subheader("Application Tracking")
    st.caption("Keep these enabled so changing a status does not make the job disappear.")
    show_applied_jobs = st.checkbox(
        "Show applied jobs",
        value=True,
        help="Turn this off only when you intentionally want to hide jobs already marked Applied.",
    )
    show_rejected_jobs = st.checkbox(
        "Show rejected jobs",
        value=True,
        help="Turn this off only when you intentionally want to hide jobs marked Rejected.",
    )

    ranking_preferences = {
        "bay_area_first": prefer_bay_area_first,
        "location_weight": location_weight,
        "intel_experience_weighting": prefer_intel_experience,
        "dft_test_product_boost": prefer_dft_test_product,
        "python_jmp_sql_boost": prefer_python_jmp_sql,
        "target_levels": target_levels,
        "recent_postings_boost": prefer_recent_postings,
        "direct_company_jobs_first": prefer_direct_company_jobs,
    }

    st.subheader("Search controls")
    include_company_queries = st.checkbox("Include company-specific searches", value=True)
    results_per_query = st.slider("Results per query", min_value=5, max_value=50, value=10, step=5)
    max_queries = st.slider("Maximum searches to run", min_value=10, max_value=200, value=100, step=10)
    new_jobs_target = st.slider("New jobs to show", min_value=25, max_value=200, value=100, step=25)
    if st.button("Clear saved search results"):
        clear_last_search()
        st.session_state.pop("search_results_df", None)
        st.session_state.pop("search_results_meta", None)
        st.rerun()

st.subheader("Resume")
uploaded_resume = st.file_uploader("Upload resume", type=["txt", "pdf", "docx"])
uploaded_text = extract_resume_text(uploaded_resume)

resume_text = st.text_area(
    "Paste or edit resume text",
    value=uploaded_text,
    height=220,
    placeholder="Paste your resume here..."
)

tab1, tab2, tab3, tab4 = st.tabs(["Search Jobs", "Search Links", "Manual Job Match", "Tracker"])

with tab1:
    st.markdown("### Search and rank jobs")

    if use_company_sites:
        supported = companies_with_native_connectors()
        unsupported = [c for c in selected_companies if c not in supported]
        st.success(f"Native career connectors enabled for: {', '.join([c for c in selected_companies if c in supported]) or 'none selected'}. No SerpAPI key is required.")
        if unsupported:
            st.caption(f"Not yet native-connected: {', '.join(unsupported[:12])}{'...' if len(unsupported) > 12 else ''}")

    if st.button("Search Jobs"):
        if not resume_text.strip():
            st.warning("Please upload or paste your resume first.")
        elif not selected_paths:
            st.warning("Please select at least one career path.")
        elif not use_adzuna and not use_company_sites:
            st.warning("Please select at least one job source.")
        else:
            queries = build_queries(selected_paths, selected_companies, include_company_queries)[:max_queries]
            st.write(f"Running {len(queries)} searches...")
            all_jobs = []

            search_errors = []
            progress_text = st.empty()
            progress_bar = st.progress(0)

            def _search_native(task):
                company, query = task
                jobs = search_native_company(
                    company=company,
                    query=query,
                    location=location,
                    limit=min(results_per_query, 20),
                )
                return company, query, jobs

            with st.spinner("Searching jobs..."):
                # Keep Adzuna sequential and unchanged. This avoids touching API-key behavior.
                for query in queries:
                    if use_adzuna:
                        if get_secret("ADZUNA_APP_ID") and get_secret("ADZUNA_APP_KEY"):
                            try:
                                raw_jobs = search_adzuna(query, location, results_per_page=results_per_query)
                                for raw in raw_jobs:
                                    all_jobs.append(normalize_adzuna_job(raw, query))
                            except Exception as e:
                                search_errors.append(f"Adzuna search failed for '{query}': {e}")
                        else:
                            search_errors.append("Adzuna is selected, but ADZUNA_APP_ID or ADZUNA_APP_KEY is missing.")
                            break

                # Step 1 upgrade: search native company feeds in parallel.
                if use_company_sites:
                    native_tasks = [
                        (company, query)
                        for query in queries
                        for company in selected_companies
                        if should_search_company_query(company, query)
                    ]

                    def _update_native_progress(completed, total, task):
                        progress_text.write(f"Searching official company feeds... {completed}/{total}")
                        progress_bar.progress(completed / total)

                    native_results, native_errors = run_parallel(
                        native_tasks,
                        _search_native,
                        max_workers=12,
                        progress_callback=_update_native_progress,
                    )

                    for _company, _query, jobs in native_results:
                        all_jobs.extend(jobs)

                    for msg in native_errors:
                        search_errors.append(f"Native connector failed: {msg}")

            progress_text.empty()
            progress_bar.empty()

            if search_errors:
                with st.expander("Search warnings"):
                    for msg in search_errors[:25]:
                        st.warning(msg)
                    if len(search_errors) > 25:
                        st.caption(f"{len(search_errors) - 25} more warnings hidden.")

            scored_jobs = []
            company_filtered_removed = 0
            for job in all_jobs:
                if selected_companies and not matches_selected_company(job, selected_companies):
                    company_filtered_removed += 1
                    continue

                job_text = f"{job['title']} {job['company']} {job['location']} {job['description']}"
                if has_excluded_keywords(job_text, exclude_keywords):
                    continue
                if bay_area_only and not is_bay_area(job["location"], job["description"]):
                    continue
                if remote_only and "remote" not in job_text.lower():
                    continue
                if hybrid_only and "hybrid" not in job_text.lower():
                    continue
                scored_jobs.append(add_scores(job, resume_text, selected_paths, custom_keywords, ranking_preferences))

            if not scored_jobs:
                st.warning("No jobs found. Try fewer filters, broader location, or another source.")
            else:
                before_dedupe = len(scored_jobs)
                df = pd.DataFrame(scored_jobs).drop_duplicates(subset=["title", "company", "location", "apply_link"])
                duplicates_removed = before_dedupe - len(df)

                # Merge persistent tracker status into the result set.
                tracked_jobs, newly_seen_count = merge_jobs_with_tracker(df.to_dict("records"))
                df = pd.DataFrame(tracked_jobs)

                df = _apply_tracker_ranking(df)
                filtered_df = _filter_results_by_status(df, show_applied_jobs, show_rejected_jobs)

                company_filter_msg = (
                    f" Removed {company_filtered_removed} results from non-selected companies."
                    if selected_companies and company_filtered_removed
                    else ""
                )
                st.session_state["search_results_df"] = df
                st.session_state["search_results_meta"] = {
                    "count": len(filtered_df),
                    "newly_seen_count": newly_seen_count,
                    "duplicates_removed": duplicates_removed,
                    "company_filter_msg": company_filter_msg,
                }
                _save_current_search(df, st.session_state["search_results_meta"])

    if st.session_state.get("search_results_df") is not None:
        stored = _apply_tracker_ranking(st.session_state["search_results_df"].copy())
        st.session_state["search_results_df"] = stored
        meta = st.session_state.get("search_results_meta", {})
        st.success(f"Current search contains {len(stored)} jobs. Newly seen: {meta.get('newly_seen_count',0)}. Removed {meta.get('duplicates_removed',0)} duplicates.{meta.get('company_filter_msg','')}")
        combined = _combine_current_and_tracked(stored)
        if combined.empty:
            st.info("No jobs available.")
        else:
            new_df = combined[combined["status"].fillna("New") == "New"].head(new_jobs_target)
            frames = {
                "New": new_df,
                "Saved": combined[combined["status"] == "Saved"],
                "Applied": combined[combined["status"] == "Applied"],
                "Interview": combined[combined["status"] == "Interview"],
                "Offer": combined[combined["status"] == "Offer"],
                "Rejected": combined[combined["status"] == "Rejected"],
            }
            counts = {s: len(frames[s]) for s in STATUSES}
            st.markdown("### Job Status Dashboard")
            st.caption("Click a card to jump to its table.")
            _status_cards(counts)
            changed=False
            for s in STATUSES:
                changed = _status_table(frames[s], s, advanced_results_view, s=="New") or changed
            if changed:
                st.rerun()
            st.markdown("### Top new matches")
            for _, row in new_df.head(10).iterrows():
                url=str(row.get("apply_link","") or "")
                with st.expander(f"{row.get('final_score','')}% — {row.get('title','')} — {row.get('company','')}"):
                    if url:
                        st.markdown(f"### [{row.get('title','')}]({url})")
                    else:
                        st.markdown(f"### {row.get('title','')}")
                    st.write(f"**Company:** {row.get('company','')}")
                    st.write(f"**Location:** {row.get('location','')}")
                    st.write(f"**Matched keywords:** {row.get('matched_keywords','')}")
                    if url:
                        st.markdown(f"**Apply:** [🔗 Open job posting]({url})")
                    key=f"smart_{row.get('job_id',row.name)}"
                    if st.button("📄 Smart Apply", key=f"btn_{key}"):
                        st.session_state[key]=True
                    if st.session_state.get(key):
                        package=build_smart_apply_package(row.to_dict(), resume_text)
                        st.markdown("#### Smart Apply Package")
                        st.write(package.tailored_summary)
                        st.write("**Keywords to emphasize:**", ", ".join(package.keywords_to_emphasize) or "None")
                        st.markdown("**Resume evidence to prioritize**")
                        for item in package.evidence_bullets:
                            st.markdown(f"- {item}")
                        st.markdown("**Possible gaps**")
                        for item in package.possible_gaps:
                            st.markdown(f"- {item}")
                        st.text_area("Cover letter draft", value=package.cover_letter, height=300, key=f"letter_{key}")
                        base=safe_filename(f"{package.company}_{package.title}")
                        c1,c2,c3=st.columns(3)
                        with c1:
                            st.download_button("Download TXT", smart_apply_text(package).encode("utf-8"), f"{base}_smart_apply.txt", "text/plain", key=f"txt_{key}")
                        with c2:
                            st.download_button("Download DOCX", smart_apply_docx_bytes(package), f"{base}_smart_apply.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", key=f"docx_{key}")
                        with c3:
                            st.download_button("Download cover letter", package.cover_letter.encode("utf-8"), f"{base}_cover_letter.txt", "text/plain", key=f"cl_{key}")

with tab2:
    st.markdown("### Search links")
    search_phrase = st.text_input("Search phrase", value="product engineer semiconductor validation DFT reliability")
    for name, link in make_search_links(search_phrase, location, selected_companies).items():
        st.markdown(f"- [{name}]({link})")
    st.markdown("### Manual company career search links — fallback only")
    for name, link in make_google_site_search_links(search_phrase, selected_companies).items():
        st.markdown(f"- [{name}]({link})")

with tab3:
    st.markdown("### Manual job match")
    pasted_job = st.text_area("Paste a job description", height=240)
    if st.button("Score Manual Job"):
        if not resume_text.strip() or not pasted_job.strip():
            st.warning("Please paste both resume and job description.")
        else:
            temp_job = {
                "title": "Manual Job", "company": "", "location": "",
                "description": pasted_job, "apply_link": "",
                "source_query": "manual", "source": "manual",
                "created": "", "salary_min": "", "salary_max": "",
            }
            scored = add_scores(temp_job, resume_text, selected_paths, custom_keywords)
            st.metric("Match Score", f"{scored['final_score']}%")
            st.write("**Matched keywords:**", scored["matched_keywords"] or "None found")
            st.write("**Missing keywords:**", scored["missing_keywords"] or "None found")

with tab4:
    st.markdown("### Job Tracker")
    summary = tracker_summary()
    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("Tracked", summary.get("Total tracked", 0))
    c2.metric("New today", summary.get("New today", 0))
    c3.metric("Saved", summary.get("Saved", 0))
    c4.metric("Applied", summary.get("Applied", 0))
    c5.metric("Interview", summary.get("Interview", 0))
    c6.metric("Offer", summary.get("Offer", 0))

    records = tracker_dataframe_records()
    if not records:
        st.info("No tracked jobs yet. Run a search first, then update job statuses in the results table.")
    else:
        tracker_df = pd.DataFrame(records)
        status_filter = st.multiselect("Show statuses", options=STATUSES, default=["New", "Saved", "Applied", "Interview", "Offer"])
        if status_filter:
            tracker_df = tracker_df[tracker_df["status"].isin(status_filter)]

        tracker_df["apply"] = tracker_df.get("apply_link", "")
        tracker_cols = ["status", "company", "title", "location", "source", "first_seen", "last_seen", "applied_date", "notes", "apply", "job_id"]
        tracker_cols = [c for c in tracker_cols if c in tracker_df.columns]
        tracker_display_cols = [c for c in tracker_cols if c != "job_id"]
        tracker_display_df = tracker_df[tracker_display_cols].copy()
        edited_tracker_df = st.data_editor(
            tracker_display_df,
            use_container_width=True,
            hide_index=True,
            column_config={
                "status": st.column_config.SelectboxColumn("Status", options=STATUSES, required=True),
                "apply": st.column_config.LinkColumn("Apply", display_text="🔗 Apply", width="small"),
            },
            disabled=[c for c in tracker_display_cols if c != "status"],
            key="tracker_results_editor",
        )
        if _process_tracker_status_edits(edited_tracker_df, tracker_df):
            st.rerun()

        st.download_button(
            "Download tracker Excel",
            to_excel_bytes(tracker_df[tracker_display_cols], sheet_name="Application Tracker"),
            "semiconductor_application_tracker.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        st.download_button(
            "Download tracker CSV",
            tracker_df[tracker_display_cols].to_csv(index=False).encode("utf-8"),
            "semiconductor_application_tracker.csv",
            "text/csv"
        )
