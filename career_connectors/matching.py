from __future__ import annotations

import re

# Words nearly every engineering title shares; matching on them alone made
# "test engineer" keep every "... Engineer" posting on a board.
_GENERIC_WORDS = {
    "engineer", "engineers", "engineering", "senior", "staff", "principal", "lead",
    "manager", "director", "intern", "junior", "associate", "specialist", "and", "the", "for",
    "development", "system", "systems", "post", "field",
}


def _distinctive_words(query: str) -> list[str]:
    words = [w for w in re.split(r"\W+", (query or "").lower()) if len(w) > 2]
    return [w for w in words if w not in _GENERIC_WORDS]


def rank_by_title(items: list[tuple[str, dict]], query: str, limit: int) -> list[dict]:
    """Keep board postings whose title contains a distinctive query word,
    best matches first, then cut to `limit`.

    Whole-board connectors (Greenhouse, Lever) return every posting, so
    matching must happen here; location is left to the app's own distance
    filter instead of being matched as words ("san", "jose").
    """
    words = _distinctive_words(query)
    if not words:
        return [job for _, job in items][:limit]
    scored = []
    for title, job in items:
        title_l = (title or "").lower()
        hits = sum(1 for w in words if re.search(rf"\b{re.escape(w)}\b", title_l))
        if hits:
            scored.append((hits, job))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [job for _, job in scored[:limit]]
