"""Where reports and their AI results live.

For now this is IN MEMORY (Python dictionaries), the same idea as
shared/store.py: we can build and test the endpoints before the database is
connected. It forgets everything when the server restarts. Later we write a
Supabase version with the SAME method names and swap it in get_report_store().
"""
import copy
import logging
import os
from datetime import datetime, timezone
from typing import Dict, List, Optional

uvicorn_log = logging.getLogger("uvicorn.error")  # shows up in the server window


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class InMemoryReportStore:
    def __init__(self) -> None:
        self.reports: Dict[str, dict] = {}
        self.ai_results: Dict[str, dict] = {}

    def add_report(self, report: dict) -> None:
        self.reports[report["id"]] = copy.deepcopy(report)

    def get_report(self, report_id: str) -> Optional[dict]:
        report = self.reports.get(report_id)
        return copy.deepcopy(report) if report else None

    def list_reports_for_reporter(self, reporter_id: str, limit: int = 50) -> List[dict]:
        mine = [r for r in self.reports.values() if r["reporter_id"] == reporter_id]
        mine.sort(key=lambda r: r["created_at"], reverse=True)
        return [copy.deepcopy(r) for r in mine[:limit]]

    def save_ai_result(self, result: dict) -> None:
        """One AIResult per report. Saving again replaces the old one."""
        self.ai_results[result["report_id"]] = copy.deepcopy(result)

    def get_ai_result(self, report_id: str) -> Optional[dict]:
        result = self.ai_results.get(report_id)
        return copy.deepcopy(result) if result else None


_store = None


def make_store():
    """Pick the store from .env.

    REPORT_STORE=memory    always use memory
    REPORT_STORE=supabase  always use the database (needs the two settings below)
    not set                use the database if SUPABASE_URL and SUPABASE_SECRET_KEY are set,
                           otherwise memory
    """
    from reports.analysis import load_env

    load_env()
    mode = os.getenv("REPORT_STORE", "").strip().lower()
    url = os.getenv("SUPABASE_URL", "").strip()
    key = os.getenv("SUPABASE_SECRET_KEY", "").strip()

    if mode == "memory" or (mode == "" and not (url and key)):
        uvicorn_log.warning("Report store: MEMORY. Reports are lost when the server stops. "
                            "Set SUPABASE_URL and SUPABASE_SECRET_KEY in .env to use the database.")
        return InMemoryReportStore()
    if not (url and key):
        raise RuntimeError("REPORT_STORE=supabase needs SUPABASE_URL and SUPABASE_SECRET_KEY in .env")

    from reports.supabase_store import SupabaseReportStore

    uvicorn_log.info("Report store: SUPABASE (%s)", url)
    return SupabaseReportStore(url, key)


def get_report_store():
    global _store
    if _store is None:
        _store = make_store()
    return _store
