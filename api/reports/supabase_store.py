"""Supabase (Postgres) version of the report store.

Same method names as InMemoryReportStore, so the endpoints do not change.
It talks to Supabase's REST interface (PostgREST) with the SECRET key, which
can read and change everything. That key must stay on the server: it lives in
.env and is never sent to the browser.

Because the secret key skips row security, the API itself decides who may see
what (see reports/router.py).
"""
import logging
from datetime import datetime, timezone
from typing import List, Optional

import httpx

from shared.errors import ApiError

log = logging.getLogger("civicpulse.reports")

# Only the columns of the contract. Member 2's helper columns (location,
# embedding) are never read or written here.
REPORT_COLUMNS = ["id", "module", "reporter_id", "text", "voice_url", "photo_urls",
                  "lat", "lng", "language", "emergency", "created_at"]
AI_COLUMNS = ["report_id", "category", "severity", "summary", "extracted",
              "confidence", "needs_human_review", "model", "created_at"]


class StoreError(ApiError):
    """The database could not be used. Details go to the log, not to the client."""

    def __init__(self) -> None:
        super().__init__("database_error", "The database could not be reached. Please try again in a moment.", 502)


def to_utc_z(value: str) -> str:
    """Postgres returns 2026-12-25T03:17:21.5+00:00; the contract wants ...Z."""
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class SupabaseReportStore:
    def __init__(self, url: str, secret_key: str, transport=None, timeout: float = 10.0) -> None:
        self.base = url.rstrip("/") + "/rest/v1"
        headers = {"apikey": secret_key, "Content-Type": "application/json"}
        if secret_key.startswith("eyJ"):  # old-style JWT keys also need this header
            headers["Authorization"] = f"Bearer {secret_key}"
        self.client = httpx.Client(headers=headers, timeout=timeout, transport=transport)

    # ------------------------------------------------------------ helpers

    def _request(self, method: str, table: str, params=None, body=None, prefer: Optional[str] = None):
        extra = {"Prefer": prefer} if prefer else None
        try:
            response = self.client.request(method, f"{self.base}/{table}", params=params, json=body, headers=extra)
        except httpx.HTTPError as e:
            log.error("Supabase request failed (%s %s): %s", method, table, e)
            raise StoreError()
        if response.status_code >= 400:
            log.error("Supabase %s %s returned %s: %s", method, table, response.status_code, response.text[:300])
            raise StoreError()
        return response

    @staticmethod
    def _report_from_row(row: dict) -> dict:
        report = {k: row.get(k) for k in REPORT_COLUMNS}
        report["created_at"] = to_utc_z(report["created_at"])
        report["photo_urls"] = report["photo_urls"] or []
        return report

    @staticmethod
    def _ai_from_row(row: dict) -> dict:
        result = {k: row.get(k) for k in AI_COLUMNS}
        result["created_at"] = to_utc_z(result["created_at"])
        return result

    # ------------------------------------------------------------ reports

    def add_report(self, report: dict) -> None:
        body = {k: report[k] for k in REPORT_COLUMNS}
        self._request("POST", "reports", body=body, prefer="return=minimal")

    def get_report(self, report_id: str) -> Optional[dict]:
        params = {"id": f"eq.{report_id}", "select": ",".join(REPORT_COLUMNS), "limit": "1"}
        rows = self._request("GET", "reports", params=params).json()
        return self._report_from_row(rows[0]) if rows else None

    def list_reports_for_reporter(self, reporter_id: str, limit: int = 50) -> List[dict]:
        params = {
            "reporter_id": f"eq.{reporter_id}",
            "select": ",".join(REPORT_COLUMNS),
            "order": "created_at.desc",
            "limit": str(limit),
        }
        rows = self._request("GET", "reports", params=params).json()
        return [self._report_from_row(r) for r in rows]

    # ------------------------------------------------------------ AI results

    def save_ai_result(self, result: dict) -> None:
        """One AIResult per report. Saving again replaces the old one."""
        body = {k: result[k] for k in AI_COLUMNS}
        self._request("POST", "ai_results", params={"on_conflict": "report_id"}, body=body,
                      prefer="resolution=merge-duplicates,return=minimal")

    def get_ai_result(self, report_id: str) -> Optional[dict]:
        params = {"report_id": f"eq.{report_id}", "select": ",".join(AI_COLUMNS), "limit": "1"}
        rows = self._request("GET", "ai_results", params=params).json()
        return self._ai_from_row(rows[0]) if rows else None
