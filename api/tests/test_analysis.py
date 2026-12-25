"""Tests for the AI step. Run from the api/ folder:  python -m pytest tests/test_analysis.py

No key and no network are needed: the model call is replaced by a fake.
"""
import json

import pytest

from reports import analysis
from reports.analysis import (
    CONFIDENCE_THRESHOLD,
    AnalysisError,
    allowed_image_url,
    build_prompt,
    build_result,
    extract_json,
    validate,
)

REPORT = {"id": "5d3f0a9e-1111-4b6e-9a10-0c5d2f6b7a01", "text": "Gaddha hai road pe", "language": "roman_ur"}

GOOD = {"category": "road_damage", "severity": 3, "summary": "A pothole.", "confidence": 0.9, "needs_human_review": False}


def test_extract_json_handles_code_fences_and_extra_words():
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('Here you go: {"a": 1} Thanks') == {"a": 1}
    with pytest.raises(ValueError):
        extract_json("no json here")
    with pytest.raises(ValueError):
        extract_json(None)


@pytest.mark.parametrize("change", [
    {"category": "pizza"},
    {"category": None},
    {"severity": 0},
    {"severity": 6},
    {"severity": "high"},
    {"summary": "  "},
    {"confidence": "sure"},
    {"needs_human_review": "no"},
])
def test_validate_refuses_answers_outside_the_contract(change):
    with pytest.raises(ValueError):
        validate({**GOOD, **change})


def test_validate_cleans_up_a_good_answer():
    clean = validate({**GOOD, "severity": "4", "confidence": 1.7, "summary": "  A pothole. "})
    assert clean["severity"] == 4
    assert clean["confidence"] == 1.0
    assert clean["summary"] == "A pothole."


def test_build_result_has_exactly_the_contract_fields():
    result = build_result(REPORT["id"], validate(GOOD), "m")
    assert list(result) == ["report_id", "category", "severity", "summary", "extracted",
                            "confidence", "needs_human_review", "model", "created_at"]
    assert result["extracted"] is None
    assert result["needs_human_review"] is False
    assert result["created_at"].endswith("Z")


def test_low_confidence_always_goes_to_a_human():
    unsure = validate({**GOOD, "confidence": CONFIDENCE_THRESHOLD - 0.01})
    assert build_result(REPORT["id"], unsure, "m")["needs_human_review"] is True
    sure = validate({**GOOD, "confidence": CONFIDENCE_THRESHOLD})
    assert build_result(REPORT["id"], sure, "m")["needs_human_review"] is False


def test_the_models_own_review_flag_is_kept():
    flagged = validate({**GOOD, "needs_human_review": True})
    assert build_result(REPORT["id"], flagged, "m")["needs_human_review"] is True


def test_prompt_changes_with_what_is_available():
    assert "no photo" in build_prompt(REPORT, has_photo=False)
    both = build_prompt(REPORT, has_photo=True)
    assert "photo of the problem and the text" in both and "Gaddha hai" in both and "Roman Urdu" in both
    photo_only = build_prompt(REPORT, has_photo=True, photo_only=True)
    assert "Gaddha hai" not in photo_only


@pytest.mark.parametrize("url, ok", [
    ("https://abc.supabase.co/storage/v1/object/public/reports/p.jpg", True),
    ("http://abc.supabase.co/storage/v1/object/public/reports/p.jpg", False),
    ("https://evil.example/storage/v1/object/public/reports/p.jpg", False),
    ("https://abc.supabase.co.evil.example/storage/v1/object/public/reports/p.jpg", False),
    ("https://abc.supabase.co/storage/v1/object/public/other/p.jpg", False),
    ("http://169.254.169.254/latest/meta-data/", False),
    ("", False),
])
def test_only_our_own_bucket_is_downloaded(url, ok):
    assert allowed_image_url(url, supabase_url="https://abc.supabase.co") is ok


def test_nothing_is_downloaded_when_supabase_url_is_not_set(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    assert allowed_image_url("https://abc.supabase.co/storage/v1/object/public/reports/p.jpg") is False


class Busy(Exception):
    code = 503


class WrongModel(Exception):
    code = 404


@pytest.fixture(autouse=True)
def no_sleeping(monkeypatch):
    waits = []
    monkeypatch.setattr(analysis.time, "sleep", lambda s: waits.append(s))
    return waits


def test_busy_server_is_retried_with_longer_waits(monkeypatch, no_sleeping):
    calls = []

    def flaky(client, model, prompt, image=None):
        calls.append(1)
        if len(calls) < 3:
            raise Busy("high demand")
        return json.dumps(GOOD)

    monkeypatch.setattr(analysis, "call_model", flaky)
    result = analysis.analyze(None, "m", REPORT)
    assert result["category"] == "road_damage"
    assert len(calls) == 3
    assert no_sleeping == [15, 30]


def test_wrong_model_name_is_not_retried(monkeypatch):
    calls = []

    def gone(client, model, prompt, image=None):
        calls.append(1)
        raise WrongModel("no longer available")

    monkeypatch.setattr(analysis, "call_model", gone)
    with pytest.raises(AnalysisError):
        analysis.analyze(None, "m", REPORT)
    assert len(calls) == 1


def test_unreadable_answers_are_retried_then_reported(monkeypatch):
    monkeypatch.setattr(analysis, "call_model", lambda *a, **k: "I cannot help")
    with pytest.raises(AnalysisError):
        analysis.analyze(None, "m", REPORT, attempts=2)


def test_analyze_report_needs_a_key_and_a_model(monkeypatch):
    monkeypatch.setattr(analysis, "load_env", lambda: None)
    monkeypatch.setattr(analysis, "_client", None)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    with pytest.raises(analysis.AnalysisConfigError):
        analysis.analyze_report(REPORT)


def test_a_report_with_no_text_and_no_usable_photo_is_skipped(monkeypatch):
    monkeypatch.setattr(analysis, "get_client", lambda: object())
    monkeypatch.setattr(analysis, "get_model", lambda: "m")
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    silent = {"id": "x", "text": None, "language": "en", "photo_urls": ["https://evil.example/a.jpg"]}
    with pytest.raises(analysis.AnalysisSkipped):
        analysis.analyze_report(silent)


def test_analyze_report_uses_text_only_when_the_photo_cannot_be_used(monkeypatch):
    seen = {}

    def fake_analyze(client, model, report, image=None, **kwargs):
        seen["image"] = image
        return {"ok": True}

    monkeypatch.setattr(analysis, "get_client", lambda: object())
    monkeypatch.setattr(analysis, "get_model", lambda: "m")
    monkeypatch.setattr(analysis, "analyze", fake_analyze)
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    report = {**REPORT, "photo_urls": ["https://evil.example/a.jpg"]}
    assert analysis.analyze_report(report) == {"ok": True}
    assert seen["image"] is None
