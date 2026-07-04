import pandas as pd
import streamlit as st

from config import TARGET_COMPANIES, CAREER_PATHS
from export.excel import to_excel_bytes
from job_sources.adzuna import search_adzuna, normalize_adzuna_job
from job_sources.queries import build_queries, make_search_links, make_google_site_search_links
from career_connectors.native import search_native_company, companies_with_native_connectors, should_search_company_query
from resume.parser import extract_resume_text
from resume.scorer import add_scores, has_excluded_keywords, is_bay_area
from utils.secrets import get_secret
from utils.parallel import run_parallel
from tracker.store import (
    VALID_STATUSES,
    attach_tracker_fields,
    load_tracker,
    save_tracker,
    tracker_to_rows,
    update_from_dataframe,
    upsert_seen_jobs,
)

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

st.set_page_config(page_title="Semiconductor Career Assistant", page_icon="🔎", layout="wide")

st.title("🔎 Semiconductor Career Assistant")
st.caption("Version 5.2 — Fast search + ranking preferences + application tracking.")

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

    selected_companies = st.multiselect(
        "Target companies",
        options=TARGET_COMPANIES,
        default=[
            "Intel", "AMD", "NVIDIA", "Apple", "KLA", "Applied Materials",
            "Lam Research", "SiTime", "Micron", "Texas Instruments",
            "Advantest", "Teradyne", "Cadence", "Synopsys", "Keysight"
        ]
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
    prefer_senior_level = st.checkbox("Senior-level preference, not internships", value=True)
    prefer_recent_postings = st.checkbox("Recent postings ranked higher, if date is available", value=False)
    prefer_direct_company_jobs = st.checkbox("Official company jobs first", value=True)
    advanced_results_view = st.checkbox(
        "Advanced results view",
        value=False,
        help="Show raw score, boosts, missing keywords, and score explanation columns."
    )

    st.subheader("Application Tracking")
    show_applied_jobs = st.checkbox("Show applied jobs", value=False)
    show_rejected_jobs = st.checkbox("Show rejected jobs", value=False)
    boost_new_jobs = st.checkbox("Boost new jobs", value=True)
    boost_saved_jobs = st.checkbox("Boost saved jobs", value=True)

    ranking_preferences = {
        "bay_area_first": prefer_bay_area_first,
        "location_weight": location_weight,
        "intel_experience_weighting": prefer_intel_experience,
        "dft_test_product_boost": prefer_dft_test_product,
        "python_jmp_sql_boost": prefer_python_jmp_sql,
        "senior_level_preference": prefer_senior_level,
        "recent_postings_boost": prefer_recent_postings,
        "direct_company_jobs_first": prefer_direct_company_jobs,
        "boost_new_jobs": boost_new_jobs,
        "boost_saved_jobs": boost_saved_jobs,
    }

    st.subheader("Search controls")
    include_company_queries = st.checkbox("Include company-specific searches", value=True)
    results_per_query = st.slider("Results per query", min_value=5, max_value=50, value=10, step=5)
    max_queries = st.slider("Maximum searches to run", min_value=10, max_value=200, value=100, step=10)

st.subheader("Resume")
uploaded_resume = st.file_uploader("Upload resume", type=["txt", "pdf", "docx"])
uploaded_text = extract_resume_text(uploaded_resume)

resume_text = st.text_area(
    "Paste or edit resume text",
    value=uploaded_text,
    height=220,
    placeholder="Paste your resume here..."
)

tracker_data = load_tracker()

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
                job = attach_tracker_fields(job, tracker_data)
                scored = add_scores(job, resume_text, selected_paths, custom_keywords, ranking_preferences)

                # Tracker-aware ranking: help the user decide what to apply to next.
                if scored.get("is_new") == "Yes" and boost_new_jobs:
                    scored["raw_score"] += 10
                    scored["preference_bonus"] = scored.get("preference_bonus", 0) + 10
                    scored["score_explanation"] += " | +10 New job"
                if scored.get("status") == "Saved" and boost_saved_jobs:
                    scored["raw_score"] += 6
                    scored["preference_bonus"] = scored.get("preference_bonus", 0) + 6
                    scored["score_explanation"] += " | +6 Saved job"
                if scored.get("status") == "Applied":
                    scored["raw_score"] = max(0, scored.get("raw_score", 0) - 20)
                    scored["score_explanation"] += " | -20 Already applied"
                if scored.get("status") == "Rejected":
                    scored["raw_score"] = max(0, scored.get("raw_score", 0) - 50)
                    scored["score_explanation"] += " | -50 Rejected"

                if scored.get("status") == "Applied" and not show_applied_jobs:
                    continue
                if scored.get("status") == "Rejected" and not show_rejected_jobs:
                    continue

                scored_jobs.append(scored)

            if not scored_jobs:
                st.warning("No jobs found. Try fewer filters, broader location, or another source.")
            else:
                before_dedupe = len(scored_jobs)
                df = pd.DataFrame(scored_jobs).drop_duplicates(subset=["title", "company", "location", "apply_link"])
                duplicates_removed = before_dedupe - len(df)

                # Remember seen jobs so tomorrow we can identify new postings.
                tracker_data = upsert_seen_jobs(df.to_dict("records"), tracker_data)
                save_tracker(tracker_data)

                # Normalize scores by the highest raw score in this search.
                # The top job becomes 100; every other job is scaled relative to it.
                # This preserves the effect of preference bonuses instead of flattening
                # many strong jobs at a capped score of 100.
                if "raw_score" not in df.columns:
                    df["raw_score"] = df["final_score"]
                max_raw_score = float(df["raw_score"].max() or 0)
                if max_raw_score > 0:
                    df["final_score"] = (df["raw_score"] / max_raw_score * 100).round().astype(int)
                else:
                    df["final_score"] = 0
                df = df.sort_values(by=["final_score", "raw_score"], ascending=False)

                company_filter_msg = (
                    f" Removed {company_filtered_removed} results from non-selected companies."
                    if selected_companies and company_filtered_removed
                    else ""
                )
                st.success(
                    f"Found {len(df)} unique results after filters. "
                    f"Removed {duplicates_removed} duplicates."
                    f"{company_filter_msg}"
                )
                m1, m2, m3, m4 = st.columns(4)
                m1.metric("New", int((df.get("is_new", "No") == "Yes").sum()) if "is_new" in df else 0)
                m2.metric("Saved", int((df.get("status", "") == "Saved").sum()) if "status" in df else 0)
                m3.metric("Applied", int((df.get("status", "") == "Applied").sum()) if "status" in df else 0)
                m4.metric("Interviews", int((df.get("status", "") == "Interview").sum()) if "status" in df else 0)
                # Clean everyday view by default. Advanced view keeps the scoring/debug columns.
                if "apply_link" in df.columns:
                    df["apply"] = df["apply_link"]
                else:
                    df["apply"] = ""

                if advanced_results_view:
                    display_cols = [
                        "final_score", "raw_score", "base_match_score", "company_boost",
                        "preference_bonus", "role_relevance_adjustment", "is_new", "status",
                        "source", "title", "company", "location", "work_mode", "bay_area_match",
                        "source_query", "matched_keywords", "missing_keywords",
                        "score_explanation", "apply", "notes", "date_first_seen", "date_applied", "job_id"
                    ]
                else:
                    display_cols = [
                        "final_score", "is_new", "status", "company", "title", "location", "work_mode",
                        "bay_area_match", "source", "matched_keywords", "apply", "notes"
                    ]

                display_cols = [c for c in display_cols if c in df.columns]
                column_config = {
                    "final_score": st.column_config.NumberColumn("Score", help="Normalized score; top result is 100."),
                    "raw_score": st.column_config.NumberColumn("Raw score", help="Unnormalized score used for sorting."),
                    "role_relevance_adjustment": st.column_config.NumberColumn("Role relevance"),
                    "apply": st.column_config.LinkColumn("Apply", display_text="🔗 Apply"),
                    "title": st.column_config.TextColumn("Title", width="large"),
                    "matched_keywords": st.column_config.TextColumn("Matched keywords", width="medium"),
                    "score_explanation": st.column_config.TextColumn("Why this score", width="large"),
                    "status": st.column_config.SelectboxColumn("Status", options=VALID_STATUSES, required=True),
                    "notes": st.column_config.TextColumn("Notes", width="medium"),
                    "is_new": st.column_config.TextColumn("New?"),
                }
                edited_df = st.data_editor(
                    df[display_cols],
                    use_container_width=True,
                    hide_index=True,
                    column_config=column_config,
                    disabled=[c for c in display_cols if c not in ["status", "notes"]],
                    key="results_editor",
                )
                if st.button("Save status changes"):
                    update_rows = edited_df.to_dict("records")
                    # Bring hidden tracker fields back when not in everyday display.
                    if "job_id" not in edited_df.columns:
                        lookup = df.set_index("apply").to_dict("index") if "apply" in df.columns else {}
                        for row in update_rows:
                            original = lookup.get(row.get("apply", ""), {})
                            row.update({k: original.get(k, row.get(k, "")) for k in ["job_id", "date_first_seen", "date_last_seen", "date_applied", "apply_link"]})
                    tracker_data = update_from_dataframe(update_rows, tracker_data)
                    save_tracker(tracker_data)
                    st.success("Saved job statuses and notes.")

                st.download_button(
                    "Download Excel",
                    to_excel_bytes(df),
                    "semiconductor_career_results_v3_0.xlsx",
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                )
                st.download_button(
                    "Download CSV",
                    df.to_csv(index=False).encode("utf-8"),
                    "semiconductor_career_results_v3_0.csv",
                    "text/csv"
                )

                st.markdown("### Top matches")
                for _, row in df.head(10).iterrows():
                    apply_url = str(row.get("apply_link", "") or "")
                    expander_title = f"{row['final_score']}% — {row['title']} — {row['company']}"
                    with st.expander(expander_title):
                        if apply_url:
                            st.markdown(f"### [{row['title']}]({apply_url})")
                        else:
                            st.markdown(f"### {row['title']}")
                        st.write(f"**Company:** {row['company']}")
                        st.write(f"**Source:** {row['source']}")
                        st.write(f"**Location:** {row['location']}")
                        st.write(f"**Why this score:** {row.get('score_explanation', '')}")
                        st.write(f"**Work mode:** {row['work_mode']}")
                        st.write(f"**Source query:** {row['source_query']}")
                        st.write(f"**Matched keywords:** {row['matched_keywords']}")
                        if advanced_results_view:
                            st.write(f"**Missing keywords:** {row['missing_keywords']}")
                        if apply_url:
                            st.markdown(f"**Apply:** [🔗 Open job posting]({apply_url})")
                        else:
                            st.write("**Apply:** No link available")
                        st.write(row["description"][:1500] + "...")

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
    st.markdown("### Application Tracker")
    tracker_rows = tracker_to_rows(load_tracker())
    if not tracker_rows:
        st.info("No tracked jobs yet. Run a search first; then save statuses from the Search Jobs tab.")
    else:
        tracker_df = pd.DataFrame(tracker_rows)
        status_filter = st.multiselect(
            "Show statuses",
            options=VALID_STATUSES,
            default=["New", "Saved", "Applied", "Interview", "Offer"],
        )
        if status_filter and "status" in tracker_df.columns:
            tracker_df = tracker_df[tracker_df["status"].isin(status_filter)]
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Tracked", len(tracker_df))
        c2.metric("Saved", int((tracker_df.get("status", "") == "Saved").sum()) if "status" in tracker_df else 0)
        c3.metric("Applied", int((tracker_df.get("status", "") == "Applied").sum()) if "status" in tracker_df else 0)
        c4.metric("Interview", int((tracker_df.get("status", "") == "Interview").sum()) if "status" in tracker_df else 0)
        c5.metric("Offer", int((tracker_df.get("status", "") == "Offer").sum()) if "status" in tracker_df else 0)

        tracker_display_cols = [
            "status", "company", "title", "location", "apply_link",
            "date_first_seen", "date_last_seen", "date_applied", "notes", "job_id"
        ]
        tracker_display_cols = [c for c in tracker_display_cols if c in tracker_df.columns]
        edited_tracker = st.data_editor(
            tracker_df[tracker_display_cols],
            use_container_width=True,
            hide_index=True,
            column_config={
                "status": st.column_config.SelectboxColumn("Status", options=VALID_STATUSES, required=True),
                "apply_link": st.column_config.LinkColumn("Apply", display_text="🔗 Apply"),
                "notes": st.column_config.TextColumn("Notes", width="large"),
            },
            disabled=[c for c in tracker_display_cols if c not in ["status", "notes"]],
            key="tracker_editor",
        )
        if st.button("Save tracker changes"):
            data = load_tracker()
            data = update_from_dataframe(edited_tracker.to_dict("records"), data)
            save_tracker(data)
            st.success("Tracker updated.")

        st.download_button(
            "Download tracker as Excel",
            to_excel_bytes(tracker_df, sheet_name="Application Tracker"),
            "semiconductor_application_tracker.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        st.download_button(
            "Download tracker CSV",
            tracker_df.to_csv(index=False).encode("utf-8"),
            "semiconductor_application_tracker.csv",
            "text/csv"
        )
