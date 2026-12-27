"""Who is calling the API?

AUTH_MODE=supabase  (real login)
    The caller sends the token Supabase gave them at login:
    "Authorization: Bearer <token>". We ask Supabase whether the token is valid,
    then read that user's role from the profiles table. The caller can NOT
    choose their own role, and the X-User-* headers are ignored.

AUTH_MODE=dev  (default, development only)
    The caller just says who they are with two headers (X-User-Id, X-User-Role).
    Anyone can fake these, so never use dev mode on a server other people can
    reach.
"""
import logging
import os
from dataclasses import dataclass
from typing import Optional

import httpx
from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from shared.errors import ApiError
from shared.supabase_store import is_uuid

log = logging.getLogger("civicpulse.auth")

ROLES = {"citizen", "officer", "volunteer", "admin"}

# Makes the "Authorize" button appear in Swagger (/docs)
bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class CurrentUser:
    id: str
    role: str


class SupabaseAuth:
    """Checks a login token with Supabase and finds the user's role."""

    def __init__(
        self,
        url: str,
        publishable_key: str,
        secret_key: str,
        transport: Optional[httpx.BaseTransport] = None,
    ):
        self.url = url.rstrip("/")
        self.publishable_key = publishable_key
        self.secret_key = secret_key
        self.client = httpx.Client(timeout=10.0, transport=transport)

    @classmethod
    def from_env(cls) -> "SupabaseAuth":
        url = os.getenv("SUPABASE_URL")
        publishable = os.getenv("SUPABASE_PUBLISHABLE_KEY")
        secret = os.getenv("SUPABASE_SECRET_KEY")
        if not (url and publishable and secret):
            raise ApiError(
                "database_error",
                "SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY and SUPABASE_SECRET_KEY must be set in api/.env",
                500,
            )
        return cls(url, publishable, secret)

    def _get(self, path: str, headers: dict, params: Optional[dict] = None) -> httpx.Response:
        try:
            return self.client.get(f"{self.url}{path}", headers=headers, params=params)
        except httpx.HTTPError as exc:
            log.error("Supabase unreachable (GET %s): %s", path, exc)
            raise ApiError("database_error", "Could not reach the login service", 502)

    def user_from_token(self, token: str) -> CurrentUser:
        # 1. Is the token valid? Ask the Auth server.
        res = self._get(
            "/auth/v1/user",
            headers={"apikey": self.publishable_key, "Authorization": f"Bearer {token}"},
        )
        if res.status_code in (400, 401, 403):
            raise ApiError("unauthenticated", "Your login is invalid or has expired", 401)
        if res.status_code != 200:
            log.error("Supabase auth/user -> %s %s", res.status_code, res.text[:300])
            raise ApiError("database_error", f"Login check failed ({res.status_code})", 502)
        user_id = res.json().get("id")
        if not user_id:
            raise ApiError("unauthenticated", "Your login is invalid or has expired", 401)

        # 2. What is this user's role? Read it from the profiles table.
        res = self._get(
            "/rest/v1/profiles",
            headers={"apikey": self.secret_key},
            params={"id": f"eq.{user_id}", "select": "role"},
        )
        if res.status_code != 200:
            log.error("Supabase profiles -> %s %s", res.status_code, res.text[:300])
            raise ApiError("database_error", f"Role lookup failed ({res.status_code})", 502)
        rows = res.json()
        if not rows or rows[0].get("role") not in ROLES:
            raise ApiError("forbidden_role", "Your account has no role assigned yet", 403)
        return CurrentUser(id=user_id, role=rows[0]["role"])


_auth_service: Optional[SupabaseAuth] = None


def get_auth_service() -> Optional[SupabaseAuth]:
    """None in dev mode. In supabase mode, the real login checker."""
    global _auth_service
    if os.getenv("AUTH_MODE", "dev") != "supabase":
        return None
    if _auth_service is None:
        _auth_service = SupabaseAuth.from_env()
    return _auth_service


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    x_user_id: Optional[str] = Header(default=None),
    x_user_role: Optional[str] = Header(default=None),
    service: Optional[SupabaseAuth] = Depends(get_auth_service),
) -> CurrentUser:
    mode = os.getenv("AUTH_MODE", "dev")

    if mode == "supabase":
        if credentials is None or not credentials.credentials:
            raise ApiError(
                "unauthenticated",
                "Log in and send your token as 'Authorization: Bearer <token>'",
                401,
            )
        return service.user_from_token(credentials.credentials)

    if mode != "dev":
        raise ApiError("database_error", f"Unknown AUTH_MODE '{mode}'", 500)

    # ---- development stand-in ----
    if not x_user_id or not x_user_role:
        raise ApiError(
            "unauthenticated",
            "Send the X-User-Id and X-User-Role headers (development mode)",
            401,
        )
    if x_user_role not in ROLES:
        raise ApiError("unauthenticated", f"Unknown role '{x_user_role}'", 401)
    # The database stores the actor as a UUID, so a made-up name like
    # "officer-1" only works with the in-memory store.
    if os.getenv("STORE_MODE", "memory") == "supabase" and not is_uuid(x_user_id):
        raise ApiError(
            "unauthenticated", "X-User-Id must be a UUID when the database is connected", 401
        )
    return CurrentUser(id=x_user_id, role=x_user_role)
