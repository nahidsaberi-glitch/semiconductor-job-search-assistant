"""Persistent cache for the most recent job search.

The cache survives normal Streamlit reruns and browser-session resets.
It is intentionally simple and file-based for a single-user deployment.
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CACHE_DIR = Path("data")
CACHE_FILE = CACHE_DIR / "last_search.json"


def _json_safe(value: Any) -> Any:
    """Convert pandas/numpy/NaN-like values into JSON-safe Python values."""
    if value is None:
        return None

    # numpy scalar support without importing numpy.
    if hasattr(value, "item"):
        try:
            value = value.item()
        except Exception:
            pass

    if isinstance(value, float) and math.isnan(value):
        return None

    if isinstance(value, (str, int, float, bool)):
        return value

    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}

    if isinstance(value, (list, tuple, set)):
        return [_json_safe(v) for v in value]

    return str(value)


def save_last_search(rows: list[dict], meta: dict | None = None) -> None:
    """Atomically save the latest search results and metadata."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "saved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "meta": _json_safe(meta or {}),
        "rows": _json_safe(rows),
    }

    temp_file = CACHE_FILE.with_suffix(".tmp")
    temp_file.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    temp_file.replace(CACHE_FILE)


def load_last_search() -> tuple[list[dict], dict]:
    """Load the latest cached search. Returns empty values if unavailable."""
    if not CACHE_FILE.exists():
        return [], {}

    try:
        payload = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return [], {}

    rows = payload.get("rows", [])
    meta = payload.get("meta", {})
    if not isinstance(rows, list):
        rows = []
    if not isinstance(meta, dict):
        meta = {}

    if payload.get("saved_at"):
        meta.setdefault("saved_at", payload["saved_at"])

    return rows, meta


def clear_last_search() -> None:
    """Delete the cached search, if present."""
    try:
        CACHE_FILE.unlink(missing_ok=True)
    except OSError:
        pass
