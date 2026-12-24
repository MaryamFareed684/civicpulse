import pytest
from fastapi.testclient import TestClient

from main import app
from shared.errors import ApiError
from shared.store import (
    COMPLAINT_CASE_ID,
    InMemoryCaseStore,
    get_store,
    make_seed_store,
)

OFFICER = {"X-User-Id": "11111111-aaaa-4aaa-8aaa-111111111111", "X-User-Role": "officer"}


def use_store(store):
    app.dependency_overrides[get_store] = lambda: store
    return TestClient(app)


@pytest.fixture(autouse=True)
def clean_overrides():
    yield
    app.dependency_overrides.clear()


def test_update_guard_refuses_when_status_changed():
    store = make_seed_store()
    assert store.update_case(COMPLAINT_CASE_ID, {"status": "verified"}, expected_status="verified") is None
    assert store.get_case(COMPLAINT_CASE_ID)["status"] == "reported"  # untouched
    updated = store.update_case(COMPLAINT_CASE_ID, {"status": "verified"}, expected_status="reported")
    assert updated["status"] == "verified"


class RacyStore(InMemoryCaseStore):
    """Another officer verifies the case right after we read it."""

    def get_case(self, case_id):
        snapshot = super().get_case(case_id)
        self.cases[case_id]["status"] = "verified"
        return snapshot


def test_two_officers_at_once_second_one_gets_409():
    store = RacyStore()
    store.cases = make_seed_store().cases
    client = use_store(store)
    res = client.post(
        f"/cases/{COMPLAINT_CASE_ID}/transition",
        headers=OFFICER,
        json={"to_status": "rejected", "note": "Duplicate"},
    )
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "invalid_status_transition"
    assert store.list_events(COMPLAINT_CASE_ID) == []  # no history for a move that did not happen


class BrokenHistoryStore(InMemoryCaseStore):
    def add_event(self, event):
        raise ApiError("database_error", "Database request failed (502)", 502)


def test_case_is_rolled_back_if_the_history_cannot_be_saved():
    store = BrokenHistoryStore()
    store.cases = make_seed_store().cases
    client = use_store(store)
    res = client.post(
        f"/cases/{COMPLAINT_CASE_ID}/transition", headers=OFFICER, json={"to_status": "verified"}
    )
    assert res.status_code == 502
    assert res.json()["error"]["code"] == "database_error"
    assert store.get_case(COMPLAINT_CASE_ID)["status"] == "reported"  # put back


def test_database_mode_requires_a_uuid_user_id(monkeypatch):
    monkeypatch.setenv("STORE_MODE", "supabase")
    client = use_store(make_seed_store())
    res = client.post(
        f"/cases/{COMPLAINT_CASE_ID}/transition",
        headers={"X-User-Id": "officer-1", "X-User-Role": "officer"},
        json={"to_status": "verified"},
    )
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "unauthenticated"
    ok = client.post(
        f"/cases/{COMPLAINT_CASE_ID}/transition", headers=OFFICER, json={"to_status": "verified"}
    )
    assert ok.status_code == 200
