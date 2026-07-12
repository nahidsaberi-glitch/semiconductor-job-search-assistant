import pandas as pd
import streamlit as st

from config import TARGET_COMPANIES, CAREER_PATHS
from export.excel import to_excel_bytes
from job_sources.adzuna import search_adzuna, normalize_adzuna_job
from job_sources.queries import build_queries, make_search_links, make_google_site_search_links
from career_connectors.native import search_native_company, companies_with_native_connectors, should_search_company_query
from resume.parser import extract_resume_text
from resume.scorer import add_scores, has_excluded_keywords, is_bay_area
from resume.smart_apply import (
    build_smart_apply_package, smart_apply_text, smart_apply_docx_bytes, safe_filename
)
from utils.career_coach import generate_career_coach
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
    """Normalize and sort by job-match score only.

    Application status is tracking metadata and never changes a job's score.
    """
    df = df.copy()
    if "raw_score" not in df.columns:
        df["raw_score"] = pd.to_numeric(df.get("final_score", 0), errors="coerce").fillna(0)

    # Remove any old status adjustment from cached rows created by earlier versions.
    if "tracker_adjustment" in df.columns:
        old_adjustment = pd.to_numeric(df["tracker_adjustment"], errors="coerce").fillna(0)
        df["raw_score"] = (
            pd.to_numeric(df["raw_score"], errors="coerce").fillna(0) - old_adjustment
        ).clip(lower=0)

    df["tracker_adjustment"] = 0
    df["raw_score"] = pd.to_numeric(df["raw_score"], errors="coerce").fillna(0).clip(lower=0)

    max_raw_score = float(df["raw_score"].max() or 0)
    if max_raw_score > 0:
        df["final_score"] = (df["raw_score"] / max_raw_score * 100).round().astype(int)
    else:
        df["final_score"] = 0
    return df.sort_values(by=["final_score", "raw_score"], ascending=False)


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
        "is_new_today": st.column_config.TextColumn("New today"),
        "raw_score": st.column_config.NumberColumn("Raw score", help="Unnormalized score used for sorting."),
        "role_relevance_adjustment": st.column_config.NumberColumn("Role relevance"),
        "apply": st.column_config.LinkColumn("Apply", display_text="🔗 Apply"),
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
    # Status changes never affect match score or ranking.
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



STATUS_SECTION_INFO = {
    "New": ("🟢", "New Jobs", "new-jobs"),
    "Saved": ("🔵", "Saved Jobs", "saved-jobs"),
    "Applied": ("🟠", "Applied Jobs", "applied-jobs"),
    "Interview": ("🟣", "Interview Jobs", "interview-jobs"),
    "Offer": ("🎉", "Offers", "offer-jobs"),
    "Rejected": ("🔴", "Rejected Jobs", "rejected-jobs"),
}


def _save_search_state(df: pd.DataFrame, meta: dict | None = None) -> None:
    """Persist the current search so Streamlit reruns or restarts do not clear it."""
    save_last_search(df.to_dict("records"), meta or {})


def _load_cached_search_into_session() -> None:
    if st.session_state.get("search_results_df") is not None:
        stored_df = st.session_state["search_results_df"].copy()
        stored_df = _apply_tracker_ranking(stored_df)
        st.session_state["search_results_df"] = stored_df

        meta = st.session_state.get("search_results_meta", {})
        if meta:
            st.success(
                f"Found {len(stored_df)} current search results. "
                f"Newly seen jobs: {meta.get('newly_seen_count', 0)}. "
                f"Removed {meta.get('duplicates_removed', 0)} duplicates."
                f"{meta.get('company_filter_msg', '')}"
            )

        combined_df = _combined_status_rows(stored_df)
        if combined_df.empty:
            st.info("No jobs available.")
        else:
            # Keep scores independent of status. Historical rows without a score
            # appear after scored rows within their own status section.
            if "final_score" in combined_df.columns:
                combined_df["_sort_score"] = pd.to_numeric(
                    combined_df["final_score"], errors="coerce"
                ).fillna(-1)
                combined_df = combined_df.sort_values("_sort_score", ascending=False)
                combined_df = combined_df.drop(columns=["_sort_score"])

            counts = {
                status: int((combined_df["status"] == status).sum())
                for status in STATUSES
            }
            counts["New"] = min(counts.get("New", 0), new_jobs_target)

            st.markdown("### Job Status Dashboard")
            st.caption("Click a card to jump directly to its table.")
            _dashboard_links(counts)

            new_df = combined_df[combined_df["status"] == "New"].head(new_jobs_target)
            status_frames = {
                "New": new_df,
                "Saved": combined_df[combined_df["status"] == "Saved"],
                "Applied": combined_df[combined_df["status"] == "Applied"],
                "Interview": combined_df[combined_df["status"] == "Interview"],
                "Offer": combined_df[combined_df["status"] == "Offer"],
                "Rejected": combined_df[combined_df["status"] == "Rejected"],
            }

            changed = False
            for status in STATUSES:
                changed = _render_status_table(
                    status_frames[status],
                    status=status,
                    advanced=advanced_results_view,
                    expanded=(status == "New"),
                ) or changed

            if changed:
                st.rerun()

            st.markdown("### Top new matches")
            for _, row in new_df.head(10).iterrows():
                apply_url = str(row.get("apply_link", "") or "")
                expander_title = f"{row.get('final_score', '')}% — {row.get('title', '')} — {row.get('company', '')}"
                with st.expander(expander_title):
                    if apply_url:
                        st.markdown(f"### [{row.get('title', '')}]({apply_url})")
                    else:
                        st.markdown(f"### {row.get('title', '')}")
                    st.write(f"**Status:** {row.get('status', 'New')}")
                    st.write(f"**Company:** {row.get('company', '')}")
                    st.write(f"**Source:** {row.get('source', '')}")
                    st.write(f"**Location:** {row.get('location', '')}")
                    st.write(f"**Why this score:** {row.get('score_explanation', '')}")
                    st.write(f"**Work mode:** {row.get('work_mode', '')}")
                    st.write(f"**Matched keywords:** {row.get('matched_keywords', '')}")
                    if apply_url:
                        st.markdown(f"**Apply:** [🔗 Open job posting]({apply_url})")

                    coach = generate_career_coach(row.to_dict(), resume_text)
                    st.markdown("---")
                    st.markdown("#### Career Coach")
                    st.markdown("**Match summary**")
                    st.write(coach["match_summary"])
                    st.markdown("**Strengths**")
                    for item in coach["strengths"]:
                        st.markdown(f"- {item}")
                    st.markdown("**Gaps**")
                    for item in coach["gaps"]:
                        st.markdown(f"- {item}")
                    st.markdown("**Resume tips**")
                    for item in coach["resume_tips"]:
                        st.markdown(f"- {item}")
                    st.markdown("**Interview questions**")
                    for idx, question in enumerate(coach["interview_questions"], start=1):
                        st.markdown(f"{idx}. {question}")

                    st.markdown("---")
                    smart_key = f"smart_apply_{row.get('job_id', row.name)}"
                    if st.button("📄 Smart Apply", key=f"smart_apply_button_{row.get('job_id', row.name)}"):
                        st.session_state[smart_key] = True

                    if st.session_state.get(smart_key):
                        package = build_smart_apply_package(row.to_dict(), resume_text)
                        st.markdown("#### Smart Apply Package")
                        st.caption("Rule-based and grounded only in the uploaded resume and available job text. Review before using.")
                        st.markdown("**Tailored professional summary**")
                        st.write(package.tailored_summary)
                        st.markdown("**Keywords to emphasize**")
                        st.write(", ".join(package.keywords_to_emphasize) if package.keywords_to_emphasize else "No verified overlapping keywords detected.")
                        st.markdown("**Resume evidence to prioritize**")
                        for item in package.evidence_bullets:
                            st.markdown(f"- {item}")
                        st.markdown("**Possible gaps — do not claim without experience**")
                        if package.possible_gaps:
                            for item in package.possible_gaps:
                                st.markdown(f"- {item}")
                        else:
                            st.write("No major gaps detected from available text.")
                        st.markdown("**Cover letter draft**")
                        st.text_area(
                            "Review and edit before using",
                            value=package.cover_letter,
                            height=300,
                            key=f"cover_letter_{row.get('job_id', row.name)}",
                        )
                        st.markdown("**Likely interview questions**")
                        for q_idx, question in enumerate(package.interview_questions, start=1):
                            st.markdown(f"{q_idx}. {question}")

                        base_name = safe_filename(f"{package.company}_{package.title}")
                        col_txt, col_docx, col_letter = st.columns(3)
                        with col_txt:
                            st.download_button(
                                "Download package TXT",
                                smart_apply_text(package).encode("utf-8"),
                                f"{base_name}_smart_apply.txt",
                                "text/plain",
                                key=f"smart_txt_{row.get('job_id', row.name)}",
                            )
                        with col_docx:
                            st.download_button(
                                "Download package DOCX",
                                smart_apply_docx_bytes(package),
                                f"{base_name}_smart_apply.docx",
                                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                                key=f"smart_docx_{row.get('job_id', row.name)}",
                            )
                        with col_letter:
                            st.download_button(
                                "Download cover letter TXT",
                                package.cover_letter.encode("utf-8"),
                                f"{base_name}_cover_letter.txt",
                                "text/plain",
                                key=f"smart_letter_{row.get('job_id', row.name)}",
                            )

                    description = str(row.get("description", "") or "")
                    if description:
                        st.write(description[:1500] + ("..." if len(description) > 1500 else ""))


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
                "apply": st.column_config.LinkColumn("Apply", display_text="🔗 Apply"),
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
