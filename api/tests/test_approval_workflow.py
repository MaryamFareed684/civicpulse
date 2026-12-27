import pytest
from fastapi.testclient import TestClient

from complaints.approval_workflow import (
    ApiClient,
    build_graph,
    finish_review,
    start_review,
)
from main import app
from shared.store import COMPLAINT_CASE_ID, EMERGENCY_CASE_ID, get_store, make_seed_store

OFFICER = {"user_id": "officer-1", "role": "officer"}
CITIZEN = {"user_id": "citizen-1", "role": "citizen"}


@pytest.fixture
def env():
    store = make_seed_store()
    app.dependency_overrides[get_store] = lambda: store
    graph = build_graph(ApiClient(TestClient(app)))
    yield graph, store
    app.dependency_overrides.clear()


def begin(graph, thread, credentials=OFFICER, case_id=COMPLAINT_CASE_ID):
    return start_review(graph, thread, case_id, "road_damage", "Large pothole", credentials)


def test_the_ai_only_suggests_the_case_is_untouched_while_paused(env):
    graph, store = env
    review = begin(graph, "t1")
    assert review["suggested_department"] == "roads"
    state = graph.get_state({"configurable": {"thread_id": "t1"}})
    assert state.next == ("officer_review",)  # waiting for a human
    assert store.get_case(COMPLAINT_CASE_ID)["status"] == "reported"
    assert store.list_events(COMPLAINT_CASE_ID) == []


def test_officer_approves_and_the_real_case_changes(env):
    graph, store = env
    begin(graph, "t1")
    result = finish_review(graph, "t1", "approve", None, OFFICER)
    assert result["final_status"] == "verified"
    assert result["error"] is None
    assert store.get_case(COMPLAINT_CASE_ID)["status"] == "verified"
    event = store.list_events(COMPLAINT_CASE_ID)[0]
    assert event["actor_id"] == "officer-1"  # the human, not the workflow


def test_officer_rejects_with_a_note(env):
    graph, store = env
    begin(graph, "t1")
    result = finish_review(graph, "t1", "reject", "Duplicate of a closed case", OFFICER)
    assert result["final_status"] == "rejected"
    assert store.list_events(COMPLAINT_CASE_ID)[0]["note"] == "Duplicate of a closed case"


def test_reject_without_a_note_is_refused_by_the_api(env):
    graph, store = env
    begin(graph, "t1")
    result = finish_review(graph, "t1", "reject", None, OFFICER)
    assert result["final_status"] is None
    assert result["error"].startswith("note_required")
    assert store.get_case(COMPLAINT_CASE_ID)["status"] == "reported"


def test_the_humans_permissions_apply_a_citizen_cannot_approve(env):
    graph, store = env
    begin(graph, "t1", credentials=CITIZEN)
    result = finish_review(graph, "t1", "approve", None, CITIZEN)
    assert result["error"].startswith("forbidden_role")
    assert store.get_case(COMPLAINT_CASE_ID)["status"] == "reported"


def test_two_cases_wait_independently(env):
    graph, store = env
    begin(graph, "case-a", case_id=COMPLAINT_CASE_ID)
    begin(graph, "case-b", case_id=EMERGENCY_CASE_ID)
    finish_review(graph, "case-a", "approve", None, OFFICER)
    assert store.get_case(COMPLAINT_CASE_ID)["status"] == "verified"
    assert store.get_case(EMERGENCY_CASE_ID)["status"] == "assigned"  # still waiting


def test_a_wrong_action_is_rejected(env):
    graph, _ = env
    begin(graph, "t1")
    with pytest.raises(ValueError):
        finish_review(graph, "t1", "maybe", None, OFFICER)


def test_login_headers():
    assert ApiClient.headers_for({"token": "abc"}) == {"Authorization": "Bearer abc"}
    assert ApiClient.headers_for(OFFICER) == {"X-User-Id": "officer-1", "X-User-Role": "officer"}
