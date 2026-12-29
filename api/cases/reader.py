"""Reading cases for the API (GET /cases and GET /cases/{id}).

Two versions with the same methods, chosen by STORE_MODE like the rest of the API:
  STORE_MODE=memory    the mock cases of shared/store.py (no database)
  STORE_MODE=supabase  the real database (cases_api view, case_reports, reports, ai_results, case_events)
"""
import os
from datetime import datetime, timezone
from typing import List, Optional, Tuple

from cases.rest import Rest
from shared.errors import ApiError
from shared.supabase_store import is_uuid

REPORT_COLUMNS = "id,module,reporter_id,text,voice_url,photo_urls,lat,lng,language,emergency,created_at"
AI_COLUMNS = "report_id,category,severity,summary,extracted,confidence,needs_human_review,model,created_at"
TIME_FIELDS = ("created_at", "updated_at", "resolved_at")

BBox = Tuple[float, float, float, float]  # min_lng, min_lat, max_lng, max_lat


def z(value):
    """Postgres sends 2026-12-10T08:00:00.5+00:00; the contract wants 2026-12-10T08:00:00Z."""
    if not value:
        return value
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return parsed.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def clean_case(row: dict) -> dict:
    case = dict(row)
    for key in TIME_FIELDS:
        if key in case:
            case[key] = z(case[key])
    return case


def sort_key(case: dict):
    return (-case["urgency_score"], _neg_time(case["created_at"]))


def _neg_time(value: str):
    return tuple(-ord(c) for c in value)  # newest first among equal scores


class SupabaseCaseReader:
    def __init__(self, rest: Rest):
        self.rest = rest

    def list_cases(self, module=None, status=None, category=None, department=None, bbox: Optional[BBox] = None,
                   assigned_to=None, limit=100, offset=0) -> List[dict]:
        params = {"select": "*", "order": "urgency_score.desc,created_at.desc",
                  "limit": str(limit), "offset": str(offset)}
        for key, value in (("module", module), ("status", status), ("category", category),
                           ("department", department), ("assigned_to", assigned_to)):
            if value:
                params[key] = f"eq.{value}"
        if bbox:
            min_lng, min_lat, max_lng, max_lat = bbox
            params["and"] = f"(lng.gte.{min_lng},lng.lte.{max_lng},lat.gte.{min_lat},lat.lte.{max_lat})"
        return [clean_case(r) for r in self.rest.select("cases_api", **params)]

    def get_case(self, case_id: str) -> Optional[dict]:
        if not is_uuid(case_id):
            return None
        rows = self.rest.select("cases_api", id=f"eq.{case_id}", limit="1")
        return clean_case(rows[0]) if rows else None

    def case_reports(self, case_id: str) -> List[dict]:
        ids = [r["report_id"] for r in self.rest.select("case_reports", select="report_id", case_id=f"eq.{case_id}")]
        if not ids:
            return []
        in_ids = "in.(" + ",".join(ids) + ")"
        reports = self.rest.select("reports", select=REPORT_COLUMNS, id=in_ids, order="created_at.asc")
        ai = {a["report_id"]: a for a in self.rest.select("ai_results", select=AI_COLUMNS, report_id=in_ids)}
        out = []
        for r in reports:
            r["created_at"] = z(r["created_at"])
            r["photo_urls"] = r["photo_urls"] or []
            a = ai.get(r["id"])
            if a:
                a["created_at"] = z(a["created_at"])
            out.append({"report": r, "ai_result": a})
        return out

    def list_events(self, case_id: str) -> List[dict]:
        events = self.rest.select("case_events", case_id=f"eq.{case_id}", order="created_at.asc")
        return [{**e, "created_at": z(e["created_at"])} for e in events]


class MemoryCaseReader:
    """Reads the mock cases of the in-memory store (shared/store.py)."""

    def __init__(self, store):
        self.store = store

    def list_cases(self, module=None, status=None, category=None, department=None, bbox: Optional[BBox] = None,
                   assigned_to=None, limit=100, offset=0) -> List[dict]:
        out = []
        for case in self.store.cases.values():
            if module and case["module"] != module or status and case["status"] != status:
                continue
            if category and case["category"] != category or department and case["department"] != department:
                continue
            if assigned_to and case["assigned_to"] != assigned_to:
                continue
            if bbox and not (bbox[0] <= case["lng"] <= bbox[2] and bbox[1] <= case["lat"] <= bbox[3]):
                continue
            out.append(clean_case(case))
        out.sort(key=sort_key)
        return out[offset:offset + limit]

    def get_case(self, case_id: str) -> Optional[dict]:
        case = self.store.get_case(case_id)
        return clean_case(case) if case else None

    def case_reports(self, case_id: str) -> List[dict]:
        return []  # the mock cases have no stored reports

    def list_events(self, case_id: str) -> List[dict]:
        return self.store.list_events(case_id)


_reader = None


def get_case_reader():
    global _reader
    if _reader is None:
        mode = os.getenv("STORE_MODE", "memory")
        if mode == "supabase":
            _reader = SupabaseCaseReader(Rest.from_env())
        elif mode == "memory":
            from shared.store import get_store
            _reader = MemoryCaseReader(get_store())
        else:
            raise ApiError("database_error", f"Unknown STORE_MODE '{mode}'", 500)
    return _reader
