"""Tests for the fixture loader (Member 2). No real database: a fake PostgREST server in memory."""
import json

import httpx

from cases.loader import load_items
from cases.rest import Rest
from shared.errors import ApiError

import pytest


class FakeSupabase:
    """Understands just enough PostgREST: upsert, select (embedding is null), patch."""

    def __init__(self):
        self.reports, self.ai_results = {}, {}
        self.calls = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path, method = request.url.path.replace("/rest/v1/", ""), request.method
        self.calls.append((method, path))
        if method == "POST" and path in ("reports", "ai_results"):
            key = "id" if path == "reports" else "report_id"
            store = self.reports if path == "reports" else self.ai_results
            for row in json.loads(request.content):
                store[row[key]] = {**store.get(row[key], {}), **row}
            return httpx.Response(201)
        if method == "GET" and path == "reports":
            return httpx.Response(200, json=[
                {"id": r["id"], "text": r["text"]} for r in self.reports.values() if not r.get("embedding")])
        if method == "PATCH" and path == "reports":
            rid = request.url.params["id"].removeprefix("eq.")
            self.reports[rid].update(json.loads(request.content))
            return httpx.Response(200, json=[self.reports[rid]])
        return httpx.Response(404)


def make_items(n=3):
    return [{
        "report": {"id": f"00000000-0000-4000-8000-00000000000{i}", "module": "complaint",
                   "reporter_id": "11111111-1111-4111-8111-111111111111", "text": f"pothole number {i}",
                   "voice_url": None, "photo_urls": [], "lat": 34.0, "lng": 71.5, "language": "en",
                   "emergency": None, "created_at": "2026-12-10T08:00:00Z"},
        "expected": {"category": "road_damage", "severity": 3, "duplicate_group": None},
    } for i in range(n)]


def fake_embed(texts):
    return [[0.5] * 768 for _ in texts]


def test_loads_reports_ai_results_and_embeddings():
    fake = FakeSupabase()
    rest = Rest("https://x.supabase.co", "sb_secret_test", transport=httpx.MockTransport(fake))
    result = load_items(rest, make_items(3), fake_embed)
    assert result == {"reports": 3, "ai_results": 3, "embedded_now": 3}
    assert all(r["embedding"].startswith("[0.5,") for r in fake.reports.values())
    ai = next(iter(fake.ai_results.values()))
    assert ai["model"] == "fixture" and ai["confidence"] == 1.0 and ai["category"] == "road_damage"
    # reports must be saved before ai_results (ai_results points at reports)
    posts = [p for m, p in fake.calls if m == "POST"]
    assert posts == ["reports", "ai_results"]


def test_running_twice_does_not_embed_again():
    fake = FakeSupabase()
    rest = Rest("https://x.supabase.co", "sb_secret_test", transport=httpx.MockTransport(fake))
    load_items(rest, make_items(2), fake_embed)
    second = load_items(rest, make_items(2), fake_embed)
    assert second["embedded_now"] == 0
    assert len(fake.reports) == 2


def test_database_failure_becomes_a_contract_error():
    rest = Rest("https://x.supabase.co", "sb_secret_test",
                transport=httpx.MockTransport(lambda req: httpx.Response(403, text="permission denied")))
    with pytest.raises(ApiError) as e:
        load_items(rest, make_items(1), fake_embed)
    assert e.value.code == "database_error" and e.value.status_code == 502
