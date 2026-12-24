"""Who is calling the API?

DEVELOPMENT STAND-IN ONLY. For now the caller says who they are with two
headers (X-User-Id, X-User-Role). Anyone can fake these, so this must never be
used in production. Task 2 (Supabase Auth) replaces get_current_user() with a
real login check; the endpoints that depend on it will not need to change.
"""
import os
from dataclasses import dataclass
from typing import Optional

from fastapi import Header

from shared.errors import ApiError

ROLES = {"citizen", "officer", "volunteer", "admin"}


@dataclass
class CurrentUser:
    id: str
    role: str


def get_current_user(
    x_user_id: Optional[str] = Header(default=None),
    x_user_role: Optional[str] = Header(default=None),
) -> CurrentUser:
    if os.getenv("AUTH_MODE", "dev") != "dev":
        raise ApiError("auth_not_configured", "Real login is not set up yet", 501)
    if not x_user_id or not x_user_role:
        raise ApiError(
            "unauthenticated",
            "Send the X-User-Id and X-User-Role headers (development mode)",
            401,
        )
    if x_user_role not in ROLES:
        raise ApiError("unauthenticated", f"Unknown role '{x_user_role}'", 401)
    return CurrentUser(id=x_user_id, role=x_user_role)
