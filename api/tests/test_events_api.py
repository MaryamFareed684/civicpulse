import pytest
from fastapi.testclient import TestClient

from main import app
from shared.store import (
    COMPLAINT_CASE_ID,
    EMERGENCY_CASE_ID,
    VOLUNTEER_ID,
    get_store,
    make_seed_store,
)


@pytest.fixture
def env():
    store = make_seed_store()
    app.dependency_overrides[get_store] = lambda: store
    yield TestClient(app), store
    app.dependency_overrides.clear()


def as_user(role, user_id="user-1"):
    return {"X-User-Id": user_id, "X-User-Role": role}


def move(client, case_id, role, to_status, **body):
    return client.post(
        f"/cases/{case_id}/transition",
        headers=as_user(role),
        json={"to_status": to_status, **body},
    )


def test_officer_sees_history_oldest_first(env):
    client, _ = env
    move(client, COMPLAINT_CASE_ID, "officer", "verified")
    move(client, COMPLAINT_CASE_ID, "officer", "assigned", assigned_to="officer-2")
    res = client.get(f"/cases/{COMPLAINT_CASE_ID}/events", headers=as_user("officer"))
    assert res.status_code == 200
    body = res.json()
    assert body["case_id"] == COMPLAINT_CASE_ID
    assert [(e["from_status"], e["to_status"]) for e in body["events"]] == [
        ("reported", "verified"),
        ("verified", "assigned"),
    ]


def test_a_case_with_no_changes_has_empty_history(env):
    client, _ = env
    res = client.get(f"/cases/{COMPLAINT_CASE_ID}/events", headers=as_user("admin"))
    assert res.status_code == 200
    assert res.json()["events"] == []


def test_failed_moves_do_not_appear_in_history(env):
    client, _ = env
    move(client, COMPLAINT_CASE_ID, "citizen", "verified")  # refused
    res = client.get(f"/cases/{COMPLAINT_CASE_ID}/events", headers=as_user("officer"))
    assert res.json()["events"] == []


def test_citizen_cannot_see_history_yet(env):
    client, _ = env
    res = client.get(f"/cases/{COMPLAINT_CASE_ID}/events", headers=as_user("citizen"))
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "forbidden_role"


def test_assigned_volunteer_sees_their_emergency_case(env):
    client, _ = env
    res = client.get(
        f"/cases/{EMERGENCY_CASE_ID}/events", headers=as_user("volunteer", VOLUNTEER_ID)
    )
    assert res.status_code == 200


def test_other_volunteer_cannot_see_it(env):
    client, _ = env
    res = client.get(
        f"/cases/{EMERGENCY_CASE_ID}/events", headers=as_user("volunteer", "other-volunteer")
    )
    assert res.status_code == 403


def test_volunteer_cannot_see_a_complaint_case(env):
    client, _ = env
    res = client.get(
        f"/cases/{COMPLAINT_CASE_ID}/events", headers=as_user("volunteer", VOLUNTEER_ID)
    )
    assert res.status_code == 403


def test_unknown_case_is_404(env):
    client, _ = env
    res = client.get("/cases/does-not-exist/events", headers=as_user("officer"))
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "case_not_found"


def test_missing_login_is_401(env):
    client, _ = env
    res = client.get(f"/cases/{COMPLAINT_CASE_ID}/events")
    assert res.status_code == 401
