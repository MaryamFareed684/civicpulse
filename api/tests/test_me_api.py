import httpx
import pytest
from fastapi.testclient import TestClient

from main import app
from shared.auth import SupabaseAuth, get_auth_service

OFFICER_ID = "61aa3d5a-9c25-4c03-9eed-d283fbbc88a5"


def test_me_in_dev_mode_returns_the_header_identity():
    res = TestClient(app).get("/me", headers={"X-User-Id": "officer-1", "X-User-Role": "officer"})
    assert res.status_code == 200
    assert res.json() == {"id": "officer-1", "role": "officer"}


def test_me_without_a_login_is_401():
    res = TestClient(app).get("/me")
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "unauthenticated"


def test_me_with_a_real_login_returns_the_role_from_the_database(monkeypatch):
    def fake(request):
        if request.url.path == "/auth/v1/user":
            return httpx.Response(200, json={"id": OFFICER_ID})
        return httpx.Response(200, json=[{"role": "officer"}])

    monkeypatch.setenv("AUTH_MODE", "supabase")
    service = SupabaseAuth("https://x.supabase.co", "sb_publishable_t", "sb_secret_t",
                           transport=httpx.MockTransport(fake))
    app.dependency_overrides[get_auth_service] = lambda: service
    try:
        res = TestClient(app).get("/me", headers={"Authorization": "Bearer good"})
    finally:
        app.dependency_overrides.clear()
    assert res.json() == {"id": OFFICER_ID, "role": "officer"}
