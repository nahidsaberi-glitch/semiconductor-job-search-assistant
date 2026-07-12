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
            parts = urlsplit(apply_link)
            key = urlunsplit((
                parts.scheme.lower(),
                parts.netloc.lower(),
                parts.path.rstrip("/"),
                "",
                "",
            )) or apply_link.lower().rstrip("/")
        except Exception:
            key = apply_link.lower().split("?", 1)[0].split("#", 1)[0].rstrip("/")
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
            }
            new_count += 1
            updated = True
        else:
            rec = tracker[job_id]
            rec["last_seen"] = today
            # Keep latest display info but preserve user fields.
            for field in [
                "company", "title", "location", "apply_link", "source",
                "matched_keywords", "work_mode", "bay_area_match",
                "description", "source_query",
            ]:
                val = _clean(job.get(field)) if field != "apply_link" else _clean(job.get("apply_link") or job.get("apply"))
                if val:
                    rec[field] = val
            for field in ["final_score", "raw_score"]:
                if job.get(field) is not None:
                    rec[field] = job.get(field)
            updated = True

        rec = tracker[job_id]
        job["status"] = rec.get("status", "New")
        job["first_seen"] = rec.get("first_seen", "")
        job["last_seen"] = rec.get("last_seen", "")
        job["applied_date"] = rec.get("applied_date", "")
        job["notes"] = rec.get("notes", "")
        job["is_new_today"] = "Yes" if rec.get("first_seen") == today else "No"

    if updated:
        save_tracker(tracker)
    return jobs, new_count


def update_job_status(job_id: str, status: str, notes: str | None = None) -> None:
    tracker = load_tracker()
    if job_id not in tracker:
        tracker[job_id] = {"job_id": job_id, "first_seen": _today(), "last_seen": _today()}
    rec = tracker[job_id]
    old_status = rec.get("status", "New")
    rec["status"] = status if status in STATUSES else "New"
    if notes is not None:
        rec["notes"] = notes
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
    records = list(load_tracker().values())
    status_order = {s: i for i, s in enumerate(STATUSES)}
    records.sort(key=lambda r: (status_order.get(r.get("status", "New"), 99), r.get("last_seen", "")), reverse=False)
    return records


def status_rank_adjustment(status: str) -> int:
    """Legacy compatibility helper. Application status never affects ranking."""
    return 0
