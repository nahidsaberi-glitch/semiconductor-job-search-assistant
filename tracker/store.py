"""Simple local job tracker for the Streamlit app.

This stores application status in a small JSON file. It is designed for a
single-user Streamlit deployment. On Streamlit Community Cloud, data can be
reset when the app is redeployed or the container is rebuilt, so the app also
keeps tracker fields in CSV/Excel exports.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

TRACKER_DIR = Path("data")
TRACKER_FILE = TRACKER_DIR / "job_tracker.json"

VALID_STATUSES = [
    "New",
    "Saved",
    "Applied",
    "Interview",
    "Rejected",
    "Offer",
    "Not applied",
]


def make_job_id(job: dict[str, Any]) -> str:
    """Create a stable ID for a job from fields that normally do not change."""
    raw = "|".join(
        str(job.get(k, "") or "").strip().lower()
        for k in ["company", "title", "location", "apply_link"]
    )
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def load_tracker() -> dict[str, dict[str, Any]]:
    if not TRACKER_FILE.exists():
        return {}
    try:
        with TRACKER_FILE.open("r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_tracker(tracker: dict[str, dict[str, Any]]) -> None:
    TRACKER_DIR.mkdir(exist_ok=True)
    with TRACKER_FILE.open("w", encoding="utf-8") as f:
        json.dump(tracker, f, indent=2, ensure_ascii=False)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def attach_tracker_fields(job: dict[str, Any], tracker: dict[str, dict[str, Any]]) -> dict[str, Any]:
    job_id = make_job_id(job)
    record = tracker.get(job_id, {})
    job["job_id"] = job_id
    job["is_new"] = "Yes" if not record else "No"
    job["status"] = record.get("status") or ("New" if not record else "Not applied")
    job["notes"] = record.get("notes", "")
    job["date_first_seen"] = record.get("date_first_seen", now_iso() if not record else "")
    job["date_last_seen"] = now_iso()
    job["date_applied"] = record.get("date_applied", "")
    return job


def upsert_seen_jobs(jobs: list[dict[str, Any]], tracker: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Record that jobs appeared in search, without overwriting user statuses."""
    seen_at = now_iso()
    for job in jobs:
        job_id = job.get("job_id") or make_job_id(job)
        if job_id not in tracker:
            tracker[job_id] = {
                "status": "New",
                "notes": "",
                "date_first_seen": seen_at,
                "date_last_seen": seen_at,
                "date_applied": "",
                "company": job.get("company", ""),
                "title": job.get("title", ""),
                "location": job.get("location", ""),
                "apply_link": job.get("apply_link", ""),
            }
        else:
            tracker[job_id]["date_last_seen"] = seen_at
            tracker[job_id].setdefault("date_first_seen", seen_at)
            tracker[job_id]["company"] = job.get("company", tracker[job_id].get("company", ""))
            tracker[job_id]["title"] = job.get("title", tracker[job_id].get("title", ""))
            tracker[job_id]["location"] = job.get("location", tracker[job_id].get("location", ""))
            tracker[job_id]["apply_link"] = job.get("apply_link", tracker[job_id].get("apply_link", ""))
    return tracker


def update_from_dataframe(rows: list[dict[str, Any]], tracker: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    updated_at = now_iso()
    for row in rows:
        job_id = row.get("job_id")
        if not job_id:
            continue
        record = tracker.setdefault(job_id, {})
        old_status = record.get("status", "")
        new_status = row.get("status", old_status or "Not applied")
        record.update({
            "status": new_status,
            "notes": row.get("notes", record.get("notes", "")),
            "date_last_seen": row.get("date_last_seen", updated_at) or updated_at,
            "company": row.get("company", record.get("company", "")),
            "title": row.get("title", record.get("title", "")),
            "location": row.get("location", record.get("location", "")),
            "apply_link": row.get("apply_link", record.get("apply_link", "")),
        })
        record.setdefault("date_first_seen", row.get("date_first_seen", updated_at) or updated_at)
        if new_status == "Applied" and old_status != "Applied" and not record.get("date_applied"):
            record["date_applied"] = updated_at[:10]
    return tracker


def tracker_to_rows(tracker: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for job_id, record in tracker.items():
        rows.append({"job_id": job_id, **record})
    return rows
