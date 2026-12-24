"""Cases and history stored in Supabase.

Same methods as InMemoryCaseStore (get_case, update_case, add_event,
list_events), so the endpoint does not change. It talks to Supabase's REST API
with the SECRET key, which only ever lives on the server (api/.env).

Tables and views used (see supabase/schema.sql and supabase/case_events.sql):
  cases_api    read a Case exactly as the contract describes it (with report_ids)
  cases        update a Case
  case_events  the history of status changes
"""
import logging
import os
import uuid
from typing import List, Optional

import httpx

from shared.errors import ApiError

log = logging.getLogger("civicpulse.supabase")


def is_uuid(value) -> bool:
    try:
        uuid.UUID(str(value))
        return True
    except ValueError:
        return False


class SupabaseCaseStore:
    def __init__(self, url: str, key: str, transport: Optional[httpx.BaseTransport] = None):
        # New-style keys (sb_secret_...) go on the "apikey" header only.
        headers = {"apikey": key, "Content-Type": "application/json"}
        if key.startswith("eyJ"):
            # Legacy JWT keys (service_role) also want a Bearer header.
            headers["Authorization"] = f"Bearer {key}"
        self.client = httpx.Client(
            base_url=url.rstrip("/") + "/rest/v1",
            headers=headers,
            timeout=10.0,
            transport=transport,
        )

    @classmethod
    def from_env(cls) -> "SupabaseCaseStore":
        url = os.getenv("SUPABASE_URL")
        key = os.getenv("SUPABASE_SECRET_KEY")
        if not url or not key:
            raise ApiError(
                "database_error",
                "SUPABASE_URL and SUPABASE_SECRET_KEY must be set in api/.env",
                500,
            )
        return cls(url, key)

    def _send(self, method: str, path: str, **kwargs):
        """Send one request. Any failure becomes a contract-shaped ApiError."""
        try:
            res = self.client.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            log.error("Supabase unreachable (%s %s): %s", method, path, exc)
            raise ApiError("database_error", "Could not reach the database", 502)
        if res.status_code >= 400:
            # The details go to the server log, not to the caller
            log.error("Supabase %s %s -> %s %s", method, path, res.status_code, res.text[:500])
            raise ApiError("database_error", f"Database request failed ({res.status_code})", 502)
        return res.json() if res.content else []

    def get_case(self, case_id: str) -> Optional[dict]:
        if not is_uuid(case_id):
            return None  # not a valid id, so it cannot exist
        rows = self._send("GET", "/cases_api", params={"id": f"eq.{case_id}", "select": "*"})
        return rows[0] if rows else None

    def update_case(
        self, case_id: str, fields: dict, expected_status: Optional[str] = None
    ) -> Optional[dict]:
        """Update a case. With expected_status the update only happens if the
        case still has that status (two officers cannot both win). Returns the
        updated Case, or None if nothing was updated."""
        params = {"id": f"eq.{case_id}"}
        if expected_status:
            params["status"] = f"eq.{expected_status}"
        rows = self._send(
            "PATCH",
            "/cases",
            params=params,
            json=fields,
            headers={"Prefer": "return=representation"},
        )
        if not rows:
            return None
        return self.get_case(case_id)

    def add_event(self, event: dict) -> None:
        self._send("POST", "/case_events", json=event)

    def list_events(self, case_id: str) -> List[dict]:
        if not is_uuid(case_id):
            return []
        return self._send(
            "GET",
            "/case_events",
            params={"case_id": f"eq.{case_id}", "select": "*", "order": "created_at.asc"},
        )
