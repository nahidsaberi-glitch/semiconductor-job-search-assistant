"""Append-only AI usage/cost log. Best-effort: a logging failure must never
break the actual feature, so all errors here are swallowed, matching the
same "optimization, not critical path" philosophy as utils/fetch_cache.py's
cache_set.

Never logs résumé text, job description text, or generated letters --
metadata only (user_id, feature, provider, model, timing, token counts,
success/error), per the privacy requirements this feature was designed
against.
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_LOG_PATH = Path("data/ai_usage_records.json")
_lock = threading.Lock()


def log_ai_usage(
    *,
    user_id: str,
    feature: str,
    provider: str,
    model: str,
    success: bool,
    latency_ms: float | None = None,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
    error_type: str | None = None,
) -> None:
    record: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "user_id": user_id,
        "feature": feature,
        "provider": provider,
        "model": model,
        "success": success,
        "latency_ms": round(latency_ms, 1) if latency_ms is not None else None,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "error_type": error_type,
    }
    try:
        with _lock:
            _LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
            records: list[Any] = []
            if _LOG_PATH.exists():
                try:
                    loaded = json.loads(_LOG_PATH.read_text(encoding="utf-8"))
                    if isinstance(loaded, list):
                        records = loaded
                except (json.JSONDecodeError, OSError):
                    records = []
            records.append(record)
            _LOG_PATH.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass
