"""Placeholder user identity. No authentication exists yet -- this is the
seam real auth will plug into later without any other service needing to
change: every record this feature writes already carries a user_id, it's
just always the same one today.

Deliberately not the app owner's real name/email -- this is a generic
development placeholder, not a hardcoded identity, so the rest of the
feature's design (candidate profiles, usage logs, etc. all keyed by
user_id) stays correct once real accounts exist.
"""
from __future__ import annotations

from dataclasses import dataclass

_DEV_USER_ID = "local-dev-user"


@dataclass(frozen=True)
class UserContext:
    user_id: str


def get_current_user() -> UserContext:
    return UserContext(user_id=_DEV_USER_ID)
