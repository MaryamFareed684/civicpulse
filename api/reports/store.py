"""Where reports and their AI results live.

For now this is IN MEMORY (Python dictionaries), the same idea as
shared/store.py: we can build and test the endpoints before the database is
connected. It forgets everything when the server restarts. Later we write a
Supabase version with the SAME method names and swap it in get_report_store().
"""
import copy
from datetime import datetime, timezone
from typing import Dict, List, Optional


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


_store = InMemoryReportStore()


def get_report_store() -> InMemoryReportStore:
    return _store
