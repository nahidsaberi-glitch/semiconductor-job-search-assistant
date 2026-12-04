"""Shared, disk-backed cache for live job-source lookups.

Every user's search re-runs the same live network calls (per Adzuna query,
per company career-site query) even when someone else searched the same
thing minutes ago. This caches each individual fetch by its own parameters
so repeated or overlapping searches skip the network call entirely, without
touching the throttling already in place for first-time (cache-miss) calls.

Backed by a plain JSON file so it costs nothing to run and works whether the
app has one user or many sharing a deployment. If this later moves to a real
backend, only cache_get/cache_set need to change to a Redis/DB-backed
implementation -- call sites stay the same.
"""

from __future__ import annotations

import atexit
import json
import threading
import time
from pathlib import Path
from typing import Any

CACHE_PATH = Path("data/fetch_cache.json")
DEFAULT_TTL_SECONDS = 30 * 60

# Entries written before each entry recorded its own lifetime ("keep") fall
# back to these: geocodes are long-lived, everything else is only ever read
# within DEFAULT_TTL_SECONDS, so keeping it longer just bloats the file
# (it reached 63MB, almost all stale Workday results).
_LEGACY_LONG_LIVED_PREFIXES = ("geocode::",)
_LEGACY_LONG_KEEP_SECONDS = 14 * 24 * 60 * 60

# Writes are batched: cache_set marks the cache dirty and a background thread
# saves at most this often. Saving the whole file on every cache_set held the
# lock for ~0.5s per write, and a search makes hundreds of writes, so every
# lookup queued behind disk I/O.
_FLUSH_INTERVAL_SECONDS = 5.0

_lock = threading.Lock()
# Loaded from disk once per process and kept authoritative in memory from
# then on -- cache_get/cache_set used to re-read (and cache_set re-write)
# the entire file on *every single call*, which turned an otherwise-fast
# in-memory cache lookup into a full-file JSON parse each time.
_cache: dict[str, dict[str, Any]] | None = None
_dirty = False
_flusher_started = False


def _keep_seconds(key: str, entry: dict[str, Any]) -> float:
    if "keep" in entry:
        return float(entry["keep"])
    if key.startswith(_LEGACY_LONG_LIVED_PREFIXES):
        return _LEGACY_LONG_KEEP_SECONDS
    return DEFAULT_TTL_SECONDS


def _prune(cache: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    now = time.time()
    return {
        key: entry for key, entry in cache.items()
        if isinstance(entry, dict) and now - entry.get("timestamp", 0) <= _keep_seconds(key, entry)
    }


def _load_from_disk() -> dict[str, dict[str, Any]]:
    if not CACHE_PATH.exists():
        return {}
    try:
        data = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}


def _ensure_loaded() -> dict[str, dict[str, Any]]:
    global _cache
    if _cache is None:
        _cache = _prune(_load_from_disk())
    return _cache


def flush() -> None:
    """Write pending changes to disk (pruning expired entries first)."""
    global _cache, _dirty
    with _lock:
        if not _dirty or _cache is None:
            return
        _cache = _prune(_cache)
        payload = json.dumps(_cache, ensure_ascii=False)
        _dirty = False
    try:
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = CACHE_PATH.with_suffix(".tmp")
        tmp_path.write_text(payload, encoding="utf-8")
        tmp_path.replace(CACHE_PATH)
    except OSError:
        pass


def _flush_loop() -> None:
    while True:
        time.sleep(_FLUSH_INTERVAL_SECONDS)
        flush()


def _start_flusher() -> None:
    global _flusher_started
    if _flusher_started:
        return
    _flusher_started = True
    threading.Thread(target=_flush_loop, name="fetch-cache-flush", daemon=True).start()
    atexit.register(flush)


def cache_get(key: str, ttl_seconds: float = DEFAULT_TTL_SECONDS) -> Any | None:
    """Return the cached value for key, or None if missing/expired/unreadable."""
    with _lock:
        entry = _ensure_loaded().get(key)
    try:
        if entry is None:
            return None
        if time.time() - entry.get("timestamp", 0) > ttl_seconds:
            return None
        return entry.get("value")
    except AttributeError:
        return None


def cache_set(key: str, value: Any, keep_seconds: float = DEFAULT_TTL_SECONDS) -> None:
    """Best-effort write. Caching is an optimization -- a failure here must
    never break the search itself, so serialization errors are swallowed.

    keep_seconds is how long the entry stays on disk; pass the longest TTL any
    reader will use for this key (e.g. geocodes are reused for months).
    """
    global _dirty
    try:
        json.dumps(value)
    except (TypeError, ValueError):
        return
    with _lock:
        _ensure_loaded()[key] = {"timestamp": time.time(), "value": value, "keep": keep_seconds}
        _dirty = True
    _start_flusher()


def make_key(*parts: str) -> str:
    """Build a normalized, stable cache key from search parameters."""
    return "::".join(str(part).strip().lower() for part in parts)
