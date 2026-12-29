"""A small client for Supabase's REST interface (PostgREST), used by Case Intelligence.

Same idea as shared/supabase_store.py and reports/supabase_store.py: it uses the SECRET
key, which stays on the server (.env). Every failure becomes a contract-shaped ApiError
with code "database_error"; the details go to the log, not to the caller.
"""
import logging
import os
from typing import Any, List, Optional

import httpx

from shared.errors import ApiError

log = logging.getLogger("civicpulse.cases")


class Rest:
    def __init__(self, url: str, key: str, transport: Optional[httpx.BaseTransport] = None):
        headers = {"apikey": key, "Content-Type": "application/json"}
        if key.startswith("eyJ"):  # old-style JWT keys also want a Bearer header
            headers["Authorization"] = f"Bearer {key}"
        self.client = httpx.Client(
            base_url=url.rstrip("/") + "/rest/v1", headers=headers, timeout=20.0, transport=transport
        )

    @classmethod
    def from_env(cls) -> "Rest":
        url, key = os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_SECRET_KEY")
        if not url or not key:
            raise ApiError("database_error", "SUPABASE_URL and SUPABASE_SECRET_KEY must be set in .env", 500)
        return cls(url, key)

    def _send(self, method: str, path: str, prefer: Optional[str] = None, **kwargs) -> Any:
        headers = {"Prefer": prefer} if prefer else None
        try:
            res = self.client.request(method, path, headers=headers, **kwargs)
        except httpx.HTTPError as exc:
            log.error("Supabase unreachable (%s %s): %s", method, path, exc)
            raise ApiError("database_error", "Could not reach the database", 502)
        if res.status_code >= 400:
            log.error("Supabase %s %s -> %s %s", method, path, res.status_code, res.text[:500])
            raise ApiError("database_error", f"Database request failed ({res.status_code})", 502)
        return res.json() if res.content else []

    # --- the few operations we need ---
    def select(self, table: str, **params) -> List[dict]:
        params.setdefault("select", "*")
        return self._send("GET", f"/{table}", params=params)

    def upsert(self, table: str, rows: List[dict], on_conflict: str) -> None:
        """Insert rows; a row whose key already exists is replaced (safe to run twice)."""
        if rows:
            self._send("POST", f"/{table}", params={"on_conflict": on_conflict}, json=rows,
                       prefer="resolution=merge-duplicates,return=minimal")

    def insert(self, table: str, rows: List[dict]) -> List[dict]:
        return self._send("POST", f"/{table}", json=rows, prefer="return=representation") if rows else []

    def patch(self, table: str, params: dict, body: dict) -> List[dict]:
        return self._send("PATCH", f"/{table}", params=params, json=body, prefer="return=representation")

    def delete(self, table: str, params: dict) -> None:
        self._send("DELETE", f"/{table}", params=params, prefer="return=minimal")

    def rpc(self, function: str, body: dict) -> List[dict]:
        return self._send("POST", f"/rpc/{function}", json=body)
