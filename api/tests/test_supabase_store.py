"""SupabaseCaseStore tests. A fake HTTP transport stands in for Supabase, so
these check WHAT we would send (URL, filters, headers) without a database."""
import json

import httpx
import pytest

from shared.errors import ApiError
from shared.supabase_store import SupabaseCaseStore

CASE_ID = "9c1e7b44-3333-4d5e-b7a8-2f3e4d5c6b7a"


def make_store(handler, key="sb_secret_test"):
    return SupabaseCaseStore(
        "https://example.supabase.co", key, transport=httpx.MockTransport(handler)
    )


def test_get_case_reads_the_cases_api_view():
    def handler(request):
        assert request.method == "GET"
        assert request.url.path == "/rest/v1/cases_api"
        assert request.url.params["id"] == f"eq.{CASE_ID}"
        assert request.headers["apikey"] == "sb_secret_test"
        assert "authorization" not in request.headers  # new keys use apikey only
        return httpx.Response(200, json=[{"id": CASE_ID, "status": "reported"}])

    case = make_store(handler).get_case(CASE_ID)
    assert case["status"] == "reported"


def test_legacy_jwt_key_also_sends_bearer_header():
    def handler(request):
        assert request.headers["authorization"] == "Bearer eyJlegacy"
        return httpx.Response(200, json=[])

    make_store(handler, key="eyJlegacy").get_case(CASE_ID)


def test_get_case_not_found_returns_none():
    store = make_store(lambda request: httpx.Response(200, json=[]))
    assert store.get_case(CASE_ID) is None


def test_invalid_id_never_calls_the_database():
    def handler(request):
        raise AssertionError("the database should not be called for a bad id")

    store = make_store(handler)
    assert store.get_case("not-a-uuid") is None
    assert store.list_events("not-a-uuid") == []


def test_update_case_only_updates_if_status_is_unchanged():
    calls = []

    def handler(request):
        calls.append(request.method)
        if request.method == "PATCH":
            assert request.url.path == "/rest/v1/cases"
            assert request.url.params["id"] == f"eq.{CASE_ID}"
            assert request.url.params["status"] == "eq.reported"
            assert request.headers["prefer"] == "return=representation"
            return httpx.Response(200, json=[{"id": CASE_ID}])
        return httpx.Response(200, json=[{"id": CASE_ID, "status": "verified"}])

    case = make_store(handler).update_case(
        CASE_ID, {"status": "verified"}, expected_status="reported"
    )
    assert case["status"] == "verified"
    assert calls == ["PATCH", "GET"]  # update, then read the case back


def test_update_case_returns_none_when_the_status_guard_misses():
    calls = []

    def handler(request):
        calls.append(request.method)
        return httpx.Response(200, json=[])  # no row matched

    result = make_store(handler).update_case(
        CASE_ID, {"status": "verified"}, expected_status="reported"
    )
    assert result is None
    assert calls == ["PATCH"]


def test_add_event_posts_to_case_events():
    event = {"id": "e1", "case_id": CASE_ID, "from_status": "reported", "to_status": "verified"}

    def handler(request):
        assert request.method == "POST"
        assert request.url.path == "/rest/v1/case_events"
        assert json.loads(request.content) == event
        return httpx.Response(201)

    make_store(handler).add_event(event)


def test_list_events_oldest_first():
    def handler(request):
        assert request.url.path == "/rest/v1/case_events"
        assert request.url.params["case_id"] == f"eq.{CASE_ID}"
        assert request.url.params["order"] == "created_at.asc"
        return httpx.Response(200, json=[{"id": "e1"}, {"id": "e2"}])

    assert len(make_store(handler).list_events(CASE_ID)) == 2


def test_database_error_becomes_a_contract_error():
    store = make_store(lambda request: httpx.Response(500, text="boom"))
    with pytest.raises(ApiError) as exc:
        store.get_case(CASE_ID)
    assert exc.value.code == "database_error"
    assert exc.value.status_code == 502
    assert "boom" not in exc.value.message  # details stay in the server log


def test_unreachable_database_becomes_a_contract_error():
    def handler(request):
        raise httpx.ConnectError("no network")

    with pytest.raises(ApiError) as exc:
        make_store(handler).get_case(CASE_ID)
    assert exc.value.code == "database_error"
