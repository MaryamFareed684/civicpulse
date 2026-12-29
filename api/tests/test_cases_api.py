"""Tests for GET /cases and GET /cases/{id} (Member 2). In-memory store, no database."""
import pytest
from fastapi.testclient import TestClient

from cases.reader import MemoryCaseReader, get_case_reader
from main import app
from shared.store import COMPLAINT_CASE_ID, EMERGENCY_CASE_ID, VOLUNTEER_ID, get_store, make_seed_store


@pytest.fixture
def env():
    store = make_seed_store()
    app.dependency_overrides[get_case_reader] = lambda: MemoryCaseReader(store)
    app.dependency_overrides[get_store] = lambda: store  # the status endpoint uses the same store
    yield TestClient(app), store
    app.dependency_overrides.clear()


def as_user(role, user_id="user-1"):
    return {"X-User-Id": user_id, "X-User-Role": role}


def test_officer_lists_only_complaint_cases(env):
    client, _ = env
    res = client.get("/cases", headers=as_user("officer"))
    assert res.status_code == 200
    cases = res.json()["cases"]
    assert cases and all(c["module"] == "complaint" for c in cases)
    assert COMPLAINT_CASE_ID in {c["id"] for c in cases}


def test_admin_sees_both_modules_most_urgent_first(env):
    client, _ = env
    cases = client.get("/cases", headers=as_user("admin")).json()["cases"]
    assert {c["module"] for c in cases} == {"complaint", "emergency"}
    scores = [c["urgency_score"] for c in cases]
    assert scores == sorted(scores, reverse=True)


def test_volunteer_sees_only_their_assigned_emergency_cases(env):
    client, store = env
    store.cases[EMERGENCY_CASE_ID]["assigned_to"] = VOLUNTEER_ID
    mine = client.get("/cases", headers=as_user("volunteer", VOLUNTEER_ID)).json()["cases"]
    assert [c["id"] for c in mine] == [EMERGENCY_CASE_ID]
    other = client.get("/cases", headers=as_user("volunteer", "someone-else")).json()["cases"]
    assert other == []


def test_citizen_cannot_list(env):
    client, _ = env
    res = client.get("/cases", headers=as_user("citizen"))
    assert res.status_code == 403 and res.json()["error"]["code"] == "forbidden_role"


def test_no_login_is_refused(env):
    client, _ = env
    res = client.get("/cases")
    assert res.status_code == 401 and res.json()["error"]["code"] == "unauthenticated"


def test_officer_cannot_ask_for_emergency_cases(env):
    client, _ = env
    res = client.get("/cases?module=emergency", headers=as_user("officer"))
    assert res.status_code == 403


def test_filters_by_status_category_and_department(env):
    client, _ = env
    admin = as_user("admin")
    assert client.get("/cases?status=resolved", headers=admin).json()["cases"] == []
    all_cases = client.get("/cases", headers=admin).json()["cases"]
    cat = all_cases[0]["category"]
    got = client.get(f"/cases?category={cat}", headers=admin).json()["cases"]
    assert got and all(c["category"] == cat for c in got)
    dept = all_cases[0]["department"]
    got = client.get(f"/cases?department={dept}", headers=admin).json()["cases"]
    assert got and all(c["department"] == dept for c in got)


def test_bbox_keeps_only_cases_inside_the_box(env):
    client, store = env
    case = store.cases[COMPLAINT_CASE_ID]
    lng, lat = case["lng"], case["lat"]
    inside = f"{lng - 0.01},{lat - 0.01},{lng + 0.01},{lat + 0.01}"
    outside = f"{lng + 1},{lat + 1},{lng + 2},{lat + 2}"
    admin = as_user("admin")
    assert COMPLAINT_CASE_ID in {c["id"] for c in client.get(f"/cases?bbox={inside}", headers=admin).json()["cases"]}
    assert client.get(f"/cases?bbox={outside}", headers=admin).json()["cases"] == []


@pytest.mark.parametrize("query", ["module=roads", "status=done", "department=police", "category=pothole",
                                   "bbox=1,2,3", "bbox=a,b,c,d", "bbox=10,10,5,5", "bbox=0,-100,1,1"])
def test_bad_filters_are_refused_with_a_contract_error(env, query):
    client, _ = env
    res = client.get(f"/cases?{query}", headers=as_user("admin"))
    assert res.status_code == 400 and res.json()["error"]["code"] == "invalid_filter"


def test_limit_and_offset_page_through_results(env):
    client, _ = env
    admin = as_user("admin")
    everything = [c["id"] for c in client.get("/cases", headers=admin).json()["cases"]]
    first = [c["id"] for c in client.get("/cases?limit=1", headers=admin).json()["cases"]]
    second = [c["id"] for c in client.get("/cases?limit=1&offset=1", headers=admin).json()["cases"]]
    assert first == everything[:1] and second == everything[1:2]
    assert client.get("/cases?limit=0", headers=admin).status_code == 422


def test_get_one_case_has_case_reports_and_events(env):
    client, _ = env
    client.post(f"/cases/{COMPLAINT_CASE_ID}/transition", headers=as_user("officer"), json={"to_status": "verified"})
    res = client.get(f"/cases/{COMPLAINT_CASE_ID}", headers=as_user("officer"))
    assert res.status_code == 200
    body = res.json()
    assert set(body) == {"case", "reports", "events"}
    assert body["case"]["id"] == COMPLAINT_CASE_ID and body["case"]["status"] == "verified"
    assert body["reports"] == []
    assert [(e["from_status"], e["to_status"]) for e in body["events"]] == [("reported", "verified")]


def test_unknown_case_is_404(env):
    client, _ = env
    res = client.get("/cases/00000000-0000-4000-8000-000000000000", headers=as_user("admin"))
    assert res.status_code == 404 and res.json()["error"]["code"] == "case_not_found"


def test_roles_that_may_not_see_a_case_get_403(env):
    client, _ = env
    assert client.get(f"/cases/{COMPLAINT_CASE_ID}", headers=as_user("citizen")).status_code == 403
    assert client.get(f"/cases/{COMPLAINT_CASE_ID}", headers=as_user("volunteer", VOLUNTEER_ID)).status_code == 403
    assert client.get(f"/cases/{EMERGENCY_CASE_ID}", headers=as_user("officer")).status_code == 403
    assert client.get(f"/cases/{EMERGENCY_CASE_ID}", headers=as_user("admin")).status_code == 200
