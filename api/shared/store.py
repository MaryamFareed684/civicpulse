"""Where cases and their history live.

For now this is IN MEMORY (a Python dictionary), so we can build and test the
endpoint before the database is connected. It forgets everything when the
server restarts. Later we write a Supabase version with the SAME method names
(get_case, update_case, add_event, list_events) and swap it in get_store().
"""
import copy
from datetime import datetime, timezone
from typing import Dict, List, Optional

# Fixed ids for the mock cases, so examples and tests can refer to them
COMPLAINT_CASE_ID = "9c1e7b44-3333-4d5e-b7a8-2f3e4d5c6b7a"
EMERGENCY_CASE_ID = "e0000000-0000-4000-8000-000000000001"
IN_PROGRESS_CASE_ID = "c0000000-0000-4000-8000-000000000003"
VOLUNTEER_ID = "11111111-1111-4111-8111-111111111111"


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def make_case(**overrides) -> dict:
    """A Case with every field from contracts.md section 5."""
    now = utc_now()
    case = {
        "id": COMPLAINT_CASE_ID,
        "module": "complaint",
        "category": "road_damage",
        "status": "reported",
        "urgency_score": 64,
        "urgency_reasons": ["12 reports", "main road"],
        "department": "roads",
        "department_reason": "Pothole on a public road falls under roads department.",
        "report_ids": [],
        "report_count": 12,
        "lat": 34.0151,
        "lng": 71.5249,
        "assigned_to": None,
        "resolution": None,
        "created_at": now,
        "updated_at": now,
        "resolved_at": None,
    }
    case.update(overrides)
    return case


class InMemoryCaseStore:
    def __init__(self) -> None:
        self.cases: Dict[str, dict] = {}
        self.events: List[dict] = []

    def add_case(self, case: dict) -> None:
        self.cases[case["id"]] = case

    def get_case(self, case_id: str) -> Optional[dict]:
        case = self.cases.get(case_id)
        return copy.deepcopy(case) if case else None

    def update_case(self, case_id: str, fields: dict) -> dict:
        self.cases[case_id].update(fields)
        return copy.deepcopy(self.cases[case_id])

    def add_event(self, event: dict) -> None:
        self.events.append(event)

    def list_events(self, case_id: str) -> List[dict]:
        return [copy.deepcopy(e) for e in self.events if e["case_id"] == case_id]


def make_seed_store() -> InMemoryCaseStore:
    store = InMemoryCaseStore()
    # 1. a fresh complaint, waiting for an officer
    store.add_case(make_case())
    # 2. an emergency case already assigned to a volunteer
    store.add_case(
        make_case(
            id=EMERGENCY_CASE_ID,
            module="emergency",
            category="rescue_stranded",
            status="assigned",
            department="disaster_management",
            department_reason="People stranded by floodwater.",
            assigned_to=VOLUNTEER_ID,
            urgency_score=95,
        )
    )
    # 3. a complaint being worked on, with an after photo already uploaded
    store.add_case(
        make_case(
            id=IN_PROGRESS_CASE_ID,
            category="garbage",
            status="in_progress",
            department="sanitation",
            department_reason="Uncollected garbage falls under sanitation.",
            assigned_to="22222222-2222-4222-8222-222222222222",
            resolution={"after_photo_url": "https://example.com/after.png", "ai_check": None},
        )
    )
    return store


_store = make_seed_store()


def get_store() -> InMemoryCaseStore:
    return _store
