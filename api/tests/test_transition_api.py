import pytest
from fastapi.testclient import TestClient

from main import app
from shared.store import (
    COMPLAINT_CASE_ID,
    EMERGENCY_CASE_ID,
    IN_PROGRESS_CASE_ID,
    VOLUNTEER_ID,
    get_store,
    make_seed_store,
)


@pytest.fixture
def env():
    """A fresh store with the mock cases for every test."""
    store = make_seed_store()
    app.dependency_overrides[get_store] = lambda: store
    yield TestClient(app), store
    app.dependency_overrides.clear()


def as_user(role, user_id="user-1"):
    return {"X-User-Id": user_id, "X-User-Role": role}


def move(client, case_id, role, to_status, user_id="user-1", **body):
    return client.post(
        f"/cases/{case_id}/transition",
        headers=as_user(role, user_id),
        json={"to_status": to_status, **body},
    )


def test_officer_verifies_case_and_event_is_written(env):
    client, store = env
    res = move(client, COMPLAINT_CASE_ID, "officer", "verified", user_id="officer-1")
    assert res.status_code == 200
    assert res.json()["case"]["status"] == "verified"
    events = store.list_events(COMPLAINT_CASE_ID)
    assert len(events) == 1
    assert events[0]["from_status"] == "reported"
    assert events[0]["to_status"] == "verified"
    assert events[0]["actor_id"] == "officer-1"
    assert events[0]["actor_role"] == "officer"


def test_full_life_of_a_case(env):
    client, store = env
    cid = COMPLAINT_CASE_ID
    assert move(client, cid, "officer", "verified").status_code == 200
    res = move(client, cid, "officer", "assigned", assigned_to="officer-2")
    assert res.status_code == 200
    assert res.json()["case"]["assigned_to"] == "officer-2"
    assert move(client, cid, "officer", "in_progress").status_code == 200
    # the after photo is uploaded by a different endpoint (task later); fake it here
    store.cases[cid]["resolution"] = {"after_photo_url": "https://example.com/after.png"}
    res = move(client, cid, "officer", "resolved")
    assert res.status_code == 200
    assert res.json()["case"]["resolved_at"] is not None
    res = move(client, cid, "admin", "in_progress", note="Problem came back")
    assert res.status_code == 200
    assert res.json()["case"]["resolved_at"] is None
    assert len(store.list_events(cid)) == 5


def test_citizen_cannot_verify(env):
    client, store = env
    res = move(client, COMPLAINT_CASE_ID, "citizen", "verified")
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "forbidden_role"


def test_reject_needs_a_note(env):
    client, _ = env
    res = move(client, COMPLAINT_CASE_ID, "officer", "rejected")
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "note_required"
    res = move(client, COMPLAINT_CASE_ID, "officer", "rejected", note="Not a civic issue")
    assert res.status_code == 200


def test_invalid_move_is_409(env):
    client, _ = env
    res = move(client, COMPLAINT_CASE_ID, "officer", "resolved")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "invalid_status_transition"


def test_assigned_needs_assignee(env):
    client, _ = env
    move(client, COMPLAINT_CASE_ID, "officer", "verified")
    res = move(client, COMPLAINT_CASE_ID, "officer", "assigned")
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "assigned_to_required"


def test_resolved_needs_after_photo(env):
    client, store = env
    store.cases[IN_PROGRESS_CASE_ID]["resolution"] = None
    res = move(client, IN_PROGRESS_CASE_ID, "officer", "resolved")
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "after_photo_required"


def test_unknown_case_is_404(env):
    client, _ = env
    res = move(client, "does-not-exist", "officer", "verified")
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "case_not_found"


def test_missing_login_headers_is_401(env):
    client, _ = env
    res = client.post(f"/cases/{COMPLAINT_CASE_ID}/transition", json={"to_status": "verified"})
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "unauthenticated"


def test_assigned_volunteer_can_start_emergency_case(env):
    client, _ = env
    res = move(client, EMERGENCY_CASE_ID, "volunteer", "in_progress", user_id=VOLUNTEER_ID)
    assert res.status_code == 200
    assert res.json()["case"]["status"] == "in_progress"


def test_volunteer_cannot_take_over_by_sending_assigned_to(env):
    client, _ = env
    res = move(
        client, EMERGENCY_CASE_ID, "volunteer", "in_progress",
        user_id="other-volunteer", assigned_to="other-volunteer",
    )
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "forbidden_role"


def test_failed_move_writes_no_event_and_changes_nothing(env):
    client, store = env
    move(client, COMPLAINT_CASE_ID, "citizen", "verified")
    assert store.list_events(COMPLAINT_CASE_ID) == []
    assert store.get_case(COMPLAINT_CASE_ID)["status"] == "reported"
