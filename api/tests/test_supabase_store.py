"""Tests for the Supabase store. Run from the api/ folder:  python -m pytest tests/test_supabase_store.py

No real database is used. A fake transport answers like Supabase would, and the
tests check what the store SENDS and how it reads the answers.
"""
import json

import httpx
import pytest

from reports import store as store_module
from reports.store import InMemoryReportStore, make_store
from reports.supabase_store import AI_COLUMNS, REPORT_COLUMNS, StoreError, SupabaseReportStore, to_utc_z
from shared.errors import ApiError

URL = "https://abc.supabase.co"
SECRET = "sb_secret_test_key"

REPORT = {
    "id": "5d3f0a9e-1111-4b6e-9a10-0c5d2f6b7a01",
    "module": "complaint",
    "reporter_id": "a1b2c3d4-2222-4c3d-8e9f-1a2b3c4d5e6f",
    "text": "Bara gaddha hai",
    "voice_url": None,
    "photo_urls": ["https://abc.supabase.co/storage/v1/object/public/reports/p.jpg"],
    "lat": 34.0151,
    "lng": 71.5249,
    "language": "roman_ur",
    "emergency": None,
    "created_at": "2026-12-25T03:17:21Z",
}
AI = {
    "report_id": REPORT["id"],
    "category": "road_damage",
    "severity": 3,
    "summary": "A pothole.",
    "extracted": None,
    "confidence": 0.87,
    "needs_human_review": False,
    "model": "m",
    "created_at": "2026-12-25T03:17:30Z",
}


class FakeSupabase:
    """Records every request and answers with whatever the test sets."""

    def __init__(self, status=200, body=None):
        self.requests = []
        self.status = status
        self.body = body if body is not None else []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(self.status, json=self.body)

    @property
    def last(self):
        return self.requests[-1]


def make(fake):
    return SupabaseReportStore(URL, SECRET, transport=httpx.MockTransport(fake))


def test_add_report_sends_only_the_contract_columns():
    fake = FakeSupabase(201)
    make(fake).add_report({**REPORT, "location": "ignored", "embedding": [1]})
    req = fake.last
    assert req.method == "POST"
    assert req.url.path == "/rest/v1/reports"
    assert req.headers["prefer"] == "return=minimal"
    body = json.loads(req.content)
    assert set(body) == set(REPORT_COLUMNS)
    assert body["photo_urls"] == REPORT["photo_urls"]
    assert body["emergency"] is None


def test_the_secret_key_is_sent_as_apikey_only():
    fake = FakeSupabase(201)
    make(fake).add_report(REPORT)
    assert fake.last.headers["apikey"] == SECRET
    assert "authorization" not in fake.last.headers


def test_old_style_jwt_keys_also_get_an_authorization_header():
    fake = FakeSupabase(201)
    store = SupabaseReportStore(URL, "eyJhbGciOi.test.key", transport=httpx.MockTransport(fake))
    store.add_report(REPORT)
    assert fake.last.headers["authorization"] == "Bearer eyJhbGciOi.test.key"


def test_get_report_reads_one_row_and_fixes_the_timestamp():
    row = {**REPORT, "created_at": "2026-12-25T03:17:21.123456+00:00", "location": "0101...", "embedding": None}
    fake = FakeSupabase(200, [row])
    report = make(fake).get_report(REPORT["id"])
    req = fake.last
    assert req.method == "GET" and req.url.path == "/rest/v1/reports"
    assert req.url.params["id"] == f"eq.{REPORT['id']}"
    assert req.url.params["select"] == ",".join(REPORT_COLUMNS)
    assert report == REPORT  # helper columns dropped, created_at ends in Z


def test_get_report_returns_none_when_there_is_no_row():
    assert make(FakeSupabase(200, [])).get_report(REPORT["id"]) is None


def test_missing_photo_list_becomes_an_empty_list():
    fake = FakeSupabase(200, [{**REPORT, "photo_urls": None}])
    assert make(fake).get_report(REPORT["id"])["photo_urls"] == []


def test_list_reports_asks_for_my_newest_reports_only():
    fake = FakeSupabase(200, [REPORT, REPORT])
    got = make(fake).list_reports_for_reporter(REPORT["reporter_id"], limit=7)
    params = fake.last.url.params
    assert params["reporter_id"] == f"eq.{REPORT['reporter_id']}"
    assert params["order"] == "created_at.desc"
    assert params["limit"] == "7"
    assert len(got) == 2


def test_save_ai_result_replaces_an_older_one():
    fake = FakeSupabase(201)
    make(fake).save_ai_result({**AI, "extra": "ignored"})
    req = fake.last
    assert req.method == "POST" and req.url.path == "/rest/v1/ai_results"
    assert req.url.params["on_conflict"] == "report_id"
    assert "resolution=merge-duplicates" in req.headers["prefer"]
    assert set(json.loads(req.content)) == set(AI_COLUMNS)


def test_get_ai_result_reads_it_back():
    fake = FakeSupabase(200, [{**AI, "created_at": "2026-12-25T03:17:30.5+00:00"}])
    assert make(fake).get_ai_result(REPORT["id"]) == AI
    assert fake.last.url.params["report_id"] == f"eq.{REPORT['id']}"
    assert make(FakeSupabase(200, [])).get_ai_result(REPORT["id"]) is None


def test_database_errors_become_a_clean_contract_error():
    store = make(FakeSupabase(401, {"message": "Invalid API key", "secret": "do-not-leak"}))
    with pytest.raises(StoreError) as info:
        store.get_report(REPORT["id"])
    err = info.value
    assert isinstance(err, ApiError)
    assert err.status_code == 502 and err.code == "database_error"
    assert "Invalid API key" not in err.message and "do-not-leak" not in err.message


def test_an_unreachable_database_is_also_a_clean_error():
    def down(request):
        raise httpx.ConnectError("no network")

    store = SupabaseReportStore(URL, SECRET, transport=httpx.MockTransport(down))
    with pytest.raises(StoreError):
        store.add_report(REPORT)


@pytest.mark.parametrize("value, expected", [
    ("2026-12-25T03:17:21Z", "2026-12-25T03:17:21Z"),
    ("2026-12-25T03:17:21.9+00:00", "2026-12-25T03:17:21Z"),
    ("2026-12-25T08:17:21+05:00", "2026-12-25T03:17:21Z"),
])
def test_timestamps_are_always_utc_with_z(value, expected):
    assert to_utc_z(value) == expected


# ---------------------------------------------------------------- choosing the store

@pytest.fixture
def clean_env(monkeypatch):
    monkeypatch.setattr("reports.analysis.load_env", lambda: None)
    for name in ("REPORT_STORE", "SUPABASE_URL", "SUPABASE_SECRET_KEY"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_memory_is_used_when_no_database_settings_exist(clean_env):
    assert isinstance(make_store(), InMemoryReportStore)


def test_database_is_used_when_both_settings_exist(clean_env):
    clean_env.setenv("SUPABASE_URL", URL)
    clean_env.setenv("SUPABASE_SECRET_KEY", SECRET)
    assert isinstance(make_store(), SupabaseReportStore)


def test_memory_can_be_forced(clean_env):
    clean_env.setenv("SUPABASE_URL", URL)
    clean_env.setenv("SUPABASE_SECRET_KEY", SECRET)
    clean_env.setenv("REPORT_STORE", "memory")
    assert isinstance(make_store(), InMemoryReportStore)


def test_asking_for_the_database_without_settings_fails_loudly(clean_env):
    clean_env.setenv("REPORT_STORE", "supabase")
    with pytest.raises(RuntimeError):
        make_store()


def test_the_store_is_created_only_once(clean_env, monkeypatch):
    monkeypatch.setattr(store_module, "_store", None)
    assert store_module.get_report_store() is store_module.get_report_store()


# ---------------------------------------------------------------- the whole API on the database store

class FakeDatabase:
    """A tiny stand-in for Supabase that remembers rows, so the real endpoints can run on top of it."""

    def __init__(self):
        self.reports = []
        self.ai = {}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        table = request.url.path.rsplit("/", 1)[-1]
        params = request.url.params
        if request.method == "POST":
            row = json.loads(request.content)
            if table == "reports":
                self.reports.append(row)
            else:
                self.ai[row["report_id"]] = row
            return httpx.Response(201)
        if table == "reports":
            rows = list(self.reports)
            if "id" in params:
                rows = [r for r in rows if r["id"] == params["id"][3:]]
            if "reporter_id" in params:
                rows = [r for r in rows if r["reporter_id"] == params["reporter_id"][3:]]
            if params.get("order") == "created_at.desc":
                rows.sort(key=lambda r: r["created_at"], reverse=True)
            rows = rows[: int(params.get("limit", 1000))]
            # Postgres sends timestamps back in its own format
            return httpx.Response(200, json=[{**r, "created_at": r["created_at"].replace("Z", ".250000+00:00")} for r in rows])
        row = self.ai.get(params["report_id"][3:])
        return httpx.Response(200, json=[{**row, "created_at": row["created_at"].replace("Z", "+00:00")}] if row else [])


def test_the_real_endpoints_work_on_top_of_the_database_store():
    from fastapi import FastAPI, Request
    from fastapi.responses import JSONResponse
    from fastapi.testclient import TestClient

    from reports.router import get_analyzer, router
    from reports.store import get_report_store

    def ai(report):
        return {**AI, "report_id": report["id"]}

    app = FastAPI()

    @app.exception_handler(ApiError)
    async def handler(request: Request, exc: ApiError):
        return JSONResponse(status_code=exc.status_code, content=exc.to_dict())

    app.include_router(router)
    db = SupabaseReportStore(URL, SECRET, transport=httpx.MockTransport(FakeDatabase()))
    app.dependency_overrides[get_report_store] = lambda: db
    app.dependency_overrides[get_analyzer] = lambda: ai
    client = TestClient(app)
    me = {"X-User-Id": REPORT["reporter_id"], "X-User-Role": "citizen"}

    body = {"text": "Bara gaddha hai", "lat": 34.0151, "lng": 71.5249, "language": "roman_ur"}
    created = client.post("/reports", json=body, headers=me).json()["report"]
    got = client.get(f"/reports/{created['id']}", headers=me).json()
    assert got["report"] == created
    assert got["ai_result"] == {"report_id": created["id"], "category": "road_damage", "summary": "A pothole."}

    listed = client.get("/my/reports", headers=me).json()["reports"]
    assert [item["report"]["id"] for item in listed] == [created["id"]]
    officer = {"X-User-Id": "11111111-2222-4333-8444-555555555555", "X-User-Role": "officer"}
    full = client.get(f"/reports/{created['id']}", headers=officer).json()["ai_result"]
    assert full["severity"] == 3 and full["confidence"] == 0.87
    assert full["created_at"].endswith("Z")
