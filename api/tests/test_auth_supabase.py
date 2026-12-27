"""Real-login tests. A fake HTTP transport stands in for Supabase, so these
check our logic (token check, role lookup, ignoring spoofed headers) without
a real login."""
import httpx
import pytest
from fastapi.testclient import TestClient

from main import app
from shared.auth import SupabaseAuth, get_auth_service
from shared.store import COMPLAINT_CASE_ID, get_store, make_seed_store

PUBLISHABLE = "sb_publishable_test"
SECRET = "sb_secret_test"
OFFICER_ID = "61aa3d5a-9c25-4c03-9eed-d283fbbc88a5"
CITIZEN_ID = "6271a760-d11f-427e-b330-7cdb253a929e"
NO_PROFILE_ID = "00000000-0000-4000-8000-00000000dead"

TOKENS = {
    "officer-token": OFFICER_ID,
    "citizen-token": CITIZEN_ID,
    "noprofile-token": NO_PROFILE_ID,
}
ROLES = {OFFICER_ID: "officer", CITIZEN_ID: "citizen", NO_PROFILE_ID: None}


def fake_supabase(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/auth/v1/user":
        assert request.headers["apikey"] == PUBLISHABLE
        token = request.headers["authorization"].removeprefix("Bearer ")
        if token not in TOKENS:
            return httpx.Response(403, json={"code": "bad_jwt"})
        return httpx.Response(200, json={"id": TOKENS[token], "email": "x@example.com"})
    if request.url.path == "/rest/v1/profiles":
        assert request.headers["apikey"] == SECRET  # roles are read with the secret key
        user_id = request.url.params["id"].removeprefix("eq.")
        role = ROLES.get(user_id)
        return httpx.Response(200, json=[{"role": role}] if role else [])
    raise AssertionError(f"unexpected request {request.url}")


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("AUTH_MODE", "supabase")
    store = make_seed_store()
    service = SupabaseAuth(
        "https://example.supabase.co", PUBLISHABLE, SECRET,
        transport=httpx.MockTransport(fake_supabase),
    )
    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_auth_service] = lambda: service
    yield TestClient(app), store
    app.dependency_overrides.clear()


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def verify(client, headers):
    return client.post(
        f"/cases/{COMPLAINT_CASE_ID}/transition", headers=headers, json={"to_status": "verified"}
    )


def test_officer_token_works_and_history_records_the_real_user(env):
    client, store = env
    res = verify(client, bearer("officer-token"))
    assert res.status_code == 200
    event = store.list_events(COMPLAINT_CASE_ID)[0]
    assert event["actor_id"] == OFFICER_ID
    assert event["actor_role"] == "officer"


def test_no_token_is_401(env):
    client, _ = env
    res = verify(client, {})
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "unauthenticated"


def test_bad_token_is_401(env):
    client, _ = env
    res = verify(client, bearer("made-up-token"))
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "unauthenticated"


def test_role_comes_from_the_database_not_from_the_caller(env):
    client, store = env
    # A citizen tries to pretend to be an admin with the old dev headers
    headers = {**bearer("citizen-token"), "X-User-Id": OFFICER_ID, "X-User-Role": "admin"}
    res = verify(client, headers)
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "forbidden_role"
    assert store.list_events(COMPLAINT_CASE_ID) == []


def test_dev_headers_alone_do_not_work_in_supabase_mode(env):
    client, _ = env
    res = verify(client, {"X-User-Id": OFFICER_ID, "X-User-Role": "officer"})
    assert res.status_code == 401


def test_valid_login_without_a_profile_is_403(env):
    client, _ = env
    res = verify(client, bearer("noprofile-token"))
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "forbidden_role"


def test_login_service_down_is_502(env, monkeypatch):
    client, _ = env

    def down(request):
        raise httpx.ConnectError("no network")

    service = SupabaseAuth(
        "https://example.supabase.co", PUBLISHABLE, SECRET, transport=httpx.MockTransport(down)
    )
    app.dependency_overrides[get_auth_service] = lambda: service
    res = verify(client, bearer("officer-token"))
    assert res.status_code == 502
    assert res.json()["error"]["code"] == "database_error"


def test_swagger_shows_the_authorize_button(env):
    client, _ = env
    schemes = client.get("/openapi.json").json()["components"]["securitySchemes"]
    assert any(s.get("scheme") == "bearer" for s in schemes.values())


def test_unknown_auth_mode_is_refused(env, monkeypatch):
    client, _ = env
    monkeypatch.setenv("AUTH_MODE", "typo")
    res = verify(client, bearer("officer-token"))
    assert res.status_code == 500
