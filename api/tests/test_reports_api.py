"""Tests for the report endpoints. Run from the api/ folder:  python -m pytest tests/test_reports_api.py

The AI model is replaced by a fake, so no key, no network and no cost.
"""
import uuid

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from reports.analysis import AnalysisConfigError, AnalysisSkipped
from reports.router import get_analyzer, router
from reports.uploads import get_media_checker
from reports.store import InMemoryReportStore, get_report_store
from shared.errors import ApiError

CITIZEN = str(uuid.uuid4())
OTHER_CITIZEN = str(uuid.uuid4())


def headers(user_id=CITIZEN, role="citizen"):
    return {"X-User-Id": user_id, "X-User-Role": role}


def good_body(**overrides):
    body = {
        "module": "complaint",
        "text": "Big pothole near the school gate.",
        "photo_urls": [],
        "lat": 34.0151,
        "lng": 71.5249,
        "language": "en",
    }
    body.update(overrides)
    return body


def fake_ai(report):
    return {
        "report_id": report["id"],
        "category": "road_damage",
        "severity": 3,
        "summary": "Pothole near a school.",
        "extracted": None,
        "confidence": 0.9,
        "needs_human_review": False,
        "model": "fake-model",
        "created_at": "2026-12-25T10:00:00Z",
    }


def make_client(analyzer=fake_ai):
    app = FastAPI()

    @app.exception_handler(ApiError)
    async def api_error_handler(request: Request, exc: ApiError):
        return JSONResponse(status_code=exc.status_code, content=exc.to_dict())

    app.include_router(router)
    store = InMemoryReportStore()
    app.dependency_overrides[get_report_store] = lambda: store
    app.dependency_overrides[get_analyzer] = lambda: analyzer
    app.dependency_overrides[get_media_checker] = lambda: (lambda url, user_id: True)
    return TestClient(app), store


def assert_contract_error(response, status, code):
    assert response.status_code == status
    body = response.json()
    assert set(body) == {"error"}
    assert body["error"]["code"] == code
    assert body["error"]["message"]


# ------------------------------------------------------------------ POST /reports

def test_create_report_follows_the_contract():
    client, store = make_client()
    r = client.post("/reports", json=good_body(), headers=headers())
    assert r.status_code == 201
    report = r.json()["report"]
    assert list(report) == ["id", "module", "reporter_id", "text", "voice_url", "photo_urls",
                            "lat", "lng", "language", "emergency", "created_at"]
    uuid.UUID(report["id"])
    assert report["reporter_id"] == CITIZEN
    assert report["module"] == "complaint"
    assert report["emergency"] is None
    assert report["created_at"].endswith("Z")
    assert r.json()["ai_result"] is None
    assert store.get_report(report["id"]) is not None


def test_analysis_runs_after_saving_and_get_returns_it():
    client, _ = make_client()
    report_id = client.post("/reports", json=good_body(), headers=headers()).json()["report"]["id"]
    got = client.get(f"/reports/{report_id}", headers=headers()).json()
    assert got["report"]["id"] == report_id
    assert got["ai_result"]["category"] == "road_damage"


def test_reporter_id_in_the_body_is_refused():
    client, _ = make_client()
    r = client.post("/reports", json=good_body(reporter_id=OTHER_CITIZEN), headers=headers())
    assert_contract_error(r, 422, "invalid_report")
    assert "reporter_id" in r.json()["error"]["message"]


@pytest.mark.parametrize("changes, expected_words", [
    ({"text": None}, "description"),
    ({"text": "   "}, "description"),
    ({"text": "a" * 1001}, "too long"),
    ({"lat": 51.5, "lng": -0.12}, "outside Pakistan"),
    ({"lat": 91}, "outside Pakistan"),
    ({"photo_urls": ["https://x.example/a.jpg"] * 6}, "up to 5"),
    ({"photo_urls": ["not a url"]}, "http"),
    ({"voice_url": "ftp://x.example/v.webm"}, "http"),
    ({"language": "fr"}, "language"),
    ({"module": "emergency"}, "emergency details"),
    ({"emergency": {"people_count": 3, "needs": ["medical"], "vulnerable": []}}, "cannot have emergency"),
])
def test_bad_reports_get_a_clear_contract_error(changes, expected_words):
    client, store = make_client()
    r = client.post("/reports", json=good_body(**changes), headers=headers())
    assert_contract_error(r, 422, "invalid_report")
    assert expected_words in r.json()["error"]["message"]
    assert store.reports == {}


def test_photo_only_and_voice_only_reports_are_allowed():
    client, _ = make_client()
    photo = good_body(text=None, photo_urls=["https://x.example/a.jpg"])
    voice = good_body(text=None, voice_url="https://x.example/v.webm")
    assert client.post("/reports", json=photo, headers=headers()).status_code == 201
    assert client.post("/reports", json=voice, headers=headers()).status_code == 201


def test_emergency_report_needs_valid_details():
    client, _ = make_client()
    ok = good_body(module="emergency", emergency={"people_count": 4, "needs": ["rescue_stranded"], "vulnerable": ["children"]})
    assert client.post("/reports", json=ok, headers=headers()).status_code == 201
    bad = good_body(module="emergency", emergency={"people_count": -1, "needs": [], "vulnerable": []})
    assert_contract_error(client.post("/reports", json=bad, headers=headers()), 422, "invalid_report")
    bad = good_body(module="emergency", emergency={"people_count": 2, "needs": ["pizza"], "vulnerable": []})
    assert_contract_error(client.post("/reports", json=bad, headers=headers()), 422, "invalid_report")


def test_needs_login_and_the_right_role():
    client, _ = make_client()
    assert_contract_error(client.post("/reports", json=good_body()), 401, "unauthenticated")
    assert_contract_error(client.post("/reports", json=good_body(), headers=headers(role="officer")), 403, "forbidden")
    assert_contract_error(client.post("/reports", json=good_body(), headers=headers(user_id="abc")), 400, "invalid_user_id")


def test_a_failing_ai_step_never_loses_the_report():
    def broken(report):
        raise RuntimeError("model is down")

    client, store = make_client(analyzer=broken)
    r = client.post("/reports", json=good_body(), headers=headers())
    assert r.status_code == 201
    report_id = r.json()["report"]["id"]
    assert store.get_report(report_id) is not None
    assert client.get(f"/reports/{report_id}", headers=headers()).json()["ai_result"] is None


# ------------------------------------------------------------------ GET

def test_unknown_or_malformed_id_is_404():
    client, _ = make_client()
    assert_contract_error(client.get(f"/reports/{uuid.uuid4()}", headers=headers()), 404, "report_not_found")
    assert_contract_error(client.get("/reports/not-a-uuid", headers=headers()), 404, "report_not_found")


def test_who_can_read_a_report():
    client, _ = make_client()
    report_id = client.post("/reports", json=good_body(), headers=headers()).json()["report"]["id"]
    url = f"/reports/{report_id}"
    assert client.get(url, headers=headers()).status_code == 200
    assert_contract_error(client.get(url, headers=headers(user_id=OTHER_CITIZEN)), 403, "forbidden")
    assert client.get(url, headers=headers(user_id=OTHER_CITIZEN, role="officer")).status_code == 200
    assert client.get(url, headers=headers(user_id=OTHER_CITIZEN, role="admin")).status_code == 200
    assert_contract_error(client.get(url, headers=headers(user_id=OTHER_CITIZEN, role="volunteer")), 403, "forbidden")


def test_volunteer_can_read_emergency_reports():
    client, _ = make_client()
    body = good_body(module="emergency", emergency={"people_count": 2, "needs": ["medical"], "vulnerable": []})
    report_id = client.post("/reports", json=body, headers=headers()).json()["report"]["id"]
    assert client.get(f"/reports/{report_id}", headers=headers(user_id=OTHER_CITIZEN, role="volunteer")).status_code == 200


def test_citizens_see_less_of_the_ai_result_than_officers():
    client, _ = make_client()
    report_id = client.post("/reports", json=good_body(), headers=headers()).json()["report"]["id"]
    citizen_view = client.get(f"/reports/{report_id}", headers=headers()).json()["ai_result"]
    officer_view = client.get(f"/reports/{report_id}", headers=headers(user_id=OTHER_CITIZEN, role="officer")).json()["ai_result"]
    assert set(citizen_view) == {"report_id", "category", "summary"}
    assert {"severity", "confidence", "needs_human_review", "model", "extracted", "created_at"} <= set(officer_view)


def test_my_reports_lists_only_my_reports_newest_first():
    client, store = make_client()
    first = client.post("/reports", json=good_body(text="first"), headers=headers()).json()["report"]["id"]
    second = client.post("/reports", json=good_body(text="second"), headers=headers()).json()["report"]["id"]
    client.post("/reports", json=good_body(text="not mine"), headers=headers(user_id=OTHER_CITIZEN))
    store.reports[first]["created_at"] = "2026-12-25T09:00:00Z"
    store.reports[second]["created_at"] = "2026-12-25T10:00:00Z"

    got = client.get("/my/reports", headers=headers()).json()["reports"]
    assert [item["report"]["id"] for item in got] == [second, first]
    assert all(item["report"]["reporter_id"] == CITIZEN for item in got)
    assert got[0]["ai_result"]["category"] == "road_damage"
    assert len(client.get("/my/reports?limit=1", headers=headers()).json()["reports"]) == 1
    assert client.get("/my/reports?limit=0", headers=headers()).status_code == 422


def test_my_reports_needs_a_uuid_user_id():
    client, _ = make_client()
    assert_contract_error(client.get("/my/reports", headers=headers(user_id="abc")), 400, "invalid_user_id")


# ------------------------------------------------------------------ POST /reports/{id}/analyze

def test_officer_can_run_the_analysis_again():
    calls = []

    def counting(report):
        calls.append(report["id"])
        return fake_ai(report)

    client, store = make_client(analyzer=counting)
    report_id = client.post("/reports", json=good_body(), headers=headers()).json()["report"]["id"]
    r = client.post(f"/reports/{report_id}/analyze", headers=headers(user_id=OTHER_CITIZEN, role="officer"))
    assert r.status_code == 200
    assert r.json()["ai_result"]["model"] == "fake-model"
    assert calls == [report_id, report_id]
    assert store.get_ai_result(report_id) is not None


def test_analyze_again_is_not_for_citizens():
    client, _ = make_client()
    report_id = client.post("/reports", json=good_body(), headers=headers()).json()["report"]["id"]
    assert_contract_error(client.post(f"/reports/{report_id}/analyze", headers=headers()), 403, "forbidden")


@pytest.mark.parametrize("error, status, code", [
    (AnalysisSkipped("Nothing to analyse"), 422, "nothing_to_analyse"),
    (AnalysisConfigError("No model set"), 503, "analysis_not_configured"),
    (RuntimeError("boom"), 502, "analysis_failed"),
])
def test_analyze_again_reports_problems_clearly(error, status, code):
    def failing(report):
        raise error

    client, store = make_client(analyzer=failing)
    report_id = client.post("/reports", json=good_body(), headers=headers()).json()["report"]["id"]
    r = client.post(f"/reports/{report_id}/analyze", headers=headers(user_id=OTHER_CITIZEN, role="officer"))
    assert_contract_error(r, status, code)
    assert store.get_ai_result(report_id) is None
