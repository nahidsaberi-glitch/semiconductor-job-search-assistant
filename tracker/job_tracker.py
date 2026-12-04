"""Persistent job-status tracking for Streamlit app.

Stores status by stable job id in data/job_tracker.json.
This is intentionally simple and file-based so it works without a database.
"""
from __future__ import annotations

from datetime import datetime
from hashlib import sha1
from pathlib import Path
import json
import re
from typing import Dict, Iterable, List, Tuple
from urllib.parse import urlsplit, urlunsplit

TRACKER_PATH = Path("data/job_tracker.json")
STATUSES = ["New", "Saved", "Applied", "Interview", "Offer", "Rejected"]


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _clean(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def make_job_id(job: dict) -> str:
    """Create a stable id for a job.

    Prefer the apply link because it usually contains the ATS requisition id.
    Fall back to company/title/location when no URL is available.
    """
    apply_link = _clean(job.get("apply_link") or job.get("apply") or "")
    if apply_link:
        try:
            parts=urlsplit(apply_link)
            key=urlunsplit((parts.scheme.lower(),parts.netloc.lower(),parts.path.rstrip("/"),"","")) or apply_link.lower().rstrip("/")
        except Exception:
            key=apply_link.lower().split("?",1)[0].split("#",1)[0].rstrip("/")
    else:
        key = "|".join([
            _clean(job.get("company")).lower(),
            _clean(job.get("title")).lower(),
            _clean(job.get("location")).lower(),
        ])
    return sha1(key.encode("utf-8", errors="ignore")).hexdigest()[:16]


def load_tracker() -> Dict[str, dict]:
    if not TRACKER_PATH.exists():
        return {}
    try:
        data = json.loads(TRACKER_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_tracker(tracker: Dict[str, dict]) -> None:
    TRACKER_PATH.parent.mkdir(parents=True, exist_ok=True)
    TRACKER_PATH.write_text(json.dumps(tracker, indent=2, ensure_ascii=False), encoding="utf-8")


def merge_jobs_with_tracker(jobs: List[dict]) -> Tuple[List[dict], int]:
    """Add tracker fields to jobs and persist newly seen jobs.

    Returns (jobs, number_of_newly_seen_jobs).
    """
    tracker = load_tracker()
    today = _today()
    new_count = 0
    updated = False

    for job in jobs:
        job_id = make_job_id(job)
        job["job_id"] = job_id
        if job_id not in tracker:
            tracker[job_id] = {
                "job_id": job_id,
                "status": "New",
                "first_seen": today,
                "last_seen": today,
                "applied_date": "",
                "notes": "",
                "next_action": "",
                "company": _clean(job.get("company")),
                "title": _clean(job.get("title")),
                "location": _clean(job.get("location")),
                "apply_link": _clean(job.get("apply_link") or job.get("apply")),
                "source": _clean(job.get("source")),
                "final_score": job.get("final_score"),
                "raw_score": job.get("raw_score"),
                "matched_keywords": _clean(job.get("matched_keywords")),
                "work_mode": _clean(job.get("work_mode")),
                "bay_area_match": _clean(job.get("bay_area_match")),
                "description": _clean(job.get("description")),
                "source_query": _clean(job.get("source_query")),
                "salary_min": job.get("salary_min"),
                "salary_max": job.get("salary_max"),
                "is_hourly": job.get("is_hourly", False),
                "date_posted": _clean(job.get("date_posted") or job.get("posted_date") or job.get("created")),
            }
            new_count += 1
            updated = True
        else:
            rec = tracker[job_id]
            rec["last_seen"] = today
            # Keep latest display info but preserve user fields.
            for field in ["company","title","location","apply_link","source","matched_keywords","work_mode","bay_area_match","description","source_query"]:
                val=_clean(job.get(field)) if field != "apply_link" else _clean(job.get("apply_link") or job.get("apply"))
                if val:
                    rec[field]=val
            for field in ["final_score","raw_score"]:
                if job.get(field) is not None:
                    rec[field]=job.get(field)
            # Salary is often only enriched later (lazily, when a user opens
            # a job's detail panel) -- backfill it here if a fuller value
            # shows up on a later search, but never erase an already-known
            # value just because this pass didn't have it.
            if job.get("salary_min") or job.get("salary_max"):
                rec["salary_min"] = job.get("salary_min")
                rec["salary_max"] = job.get("salary_max")
                rec["is_hourly"] = job.get("is_hourly", False)
            date_posted = _clean(job.get("date_posted") or job.get("posted_date") or job.get("created"))
            if date_posted:
                rec["date_posted"] = date_posted
            rec.setdefault("next_action", "")
            updated = True

        rec = tracker[job_id]
        job["status"] = rec.get("status", "New")
        job["first_seen"] = rec.get("first_seen", "")
        job["last_seen"] = rec.get("last_seen", "")
        job["applied_date"] = rec.get("applied_date", "")
        job["notes"] = rec.get("notes", "")
        job["next_action"] = rec.get("next_action", "")
        job["is_new_today"] = "Yes" if rec.get("first_seen") == today else "No"

    if updated:
        save_tracker(tracker)
    return jobs, new_count


def update_job_status(job_id: str, status: str, notes: str | None = None, next_action: str | None = None) -> None:
    tracker = load_tracker()
    if job_id not in tracker:
        tracker[job_id] = {"job_id": job_id, "first_seen": _today(), "last_seen": _today()}
    rec = tracker[job_id]
    old_status = rec.get("status", "New")
    rec["status"] = status if status in STATUSES else "New"
    if notes is not None:
        rec["notes"] = notes
    if next_action is not None:
        rec["next_action"] = next_action
    if rec["status"] == "Applied" and old_status != "Applied" and not rec.get("applied_date"):
        rec["applied_date"] = _today()
    save_tracker(tracker)


def tracker_summary() -> dict:
    tracker = load_tracker()
    today = _today()
    counts = {s: 0 for s in STATUSES}
    new_today = 0
    for rec in tracker.values():
        status = rec.get("status", "New")
        counts[status] = counts.get(status, 0) + 1
        if rec.get("first_seen") == today:
            new_today += 1
    counts["New today"] = new_today
    counts["Total tracked"] = len(tracker)
    return counts


def tracker_dataframe_records() -> list[dict]:
    """Every tracked job, ordered so the ones a user actually acted on
    surface first instead of being buried under auto-tracked "New" noise.

    Every search result becomes a "New" tracker entry automatically (see
    merge_jobs_with_tracker), regardless of whether the user ever looks at
    it -- after even a few searches, "New" dwarfs every other status by a
    huge margin. Sorting "New" first (the previous behavior, following
    STATUSES order) put a user's actual "Saved"/"Applied" jobs at the very
    bottom of a list thousands of rows long, effectively invisible.
    """
    records = list(load_tracker().values())
    # Stable-sorted twice: first by recency (so ties within the same status
    # land most-recent-first), then by status priority, which -- being a
    # stable sort -- preserves that recency order within each status group.
    records.sort(key=lambda r: r.get("last_seen", ""), reverse=True)
    display_priority = ["Saved", "Applied", "Interview", "Offer", "Rejected", "New"]
    priority = {s: i for i, s in enumerate(display_priority)}
    records.sort(key=lambda r: priority.get(r.get("status", "New"), len(display_priority)))
    return records


def status_rank_adjustment(status: str) -> int:
    """Legacy helper; status does not affect ranking."""
    return 0
