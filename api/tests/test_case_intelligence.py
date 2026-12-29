"""Tests for case creation and measuring (Member 2). No network: InMemoryCaseDB and made-up embeddings."""
import json
import random
from datetime import datetime, timezone
from pathlib import Path

import pytest

from cases.db import InMemoryCaseDB
from cases.evaluation import evaluate
from cases.intelligence import department_for, process_pending, process_report, summarize, urgency

NOW = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)
FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "complaints" / "m2_duplicates.json"


def unit(v):
    n = sum(x * x for x in v) ** 0.5
    return [x / n for x in v]


def direction(seed, dim):
    rng = random.Random(seed)  # one generator, so every number is different
    return unit([rng.gauss(0, 1) for _ in range(dim)])


def vec(seed, noise_seed=None, noise=0.0, dim=32):
    base = direction(seed, dim)
    if not noise:
        return base
    jitter = direction(noise_seed, dim)
    return unit([b + noise * j for b, j in zip(base, jitter)])


def add(db, rid, emb, lat=34.0151, lng=71.5249, created="2026-12-10T08:00:00Z", category="road_damage",
        severity=3, ai=True, module="complaint"):
    db.add({"id": rid, "module": module, "reporter_id": "r", "text": "t", "photo_urls": [], "lat": lat, "lng": lng,
            "language": "en", "emergency": None, "created_at": created,
            "embedding": "[" + ",".join(map(str, emb)) + "]"},
           {"report_id": rid, "category": category, "severity": severity, "summary": "s", "confidence": 1.0,
            "needs_human_review": False, "model": "fixture"} if ai else None)


def test_first_report_creates_a_case_with_contract_fields():
    db = InMemoryCaseDB()
    add(db, "a", vec(1), severity=4)
    res = process_report(db, "a", now=NOW)
    case = db.get_case(res["case_id"])
    assert res["action"] == "created"
    assert case["status"] == "reported" and case["report_count"] == 1
    assert case["lat"] == 34.0151 and case["lng"] == 71.5249
    assert (case["category"], case["department"]) == ("road_damage", "roads")
    assert case["assigned_to"] is None and case["resolution"] is None
    assert 0 <= case["urgency_score"] <= 100 and case["urgency_reasons"]


def test_similar_nearby_report_joins_and_center_moves():
    db = InMemoryCaseDB()
    add(db, "a", vec(1), lat=34.0150, lng=71.5250)
    add(db, "b", vec(1, 2, 0.1), lat=34.0152, lng=71.5252, created="2026-12-11T08:00:00Z")
    first = process_report(db, "a", now=NOW)
    second = process_report(db, "b", now=NOW)
    assert second["action"] == "joined" and second["case_id"] == first["case_id"]
    case = db.get_case(first["case_id"])
    assert case["report_count"] == 2
    assert case["lat"] == 34.0151 and case["lng"] == 71.5251
    assert len(db.members(first["case_id"])) == 2


def test_different_meaning_nearby_does_not_join():
    db = InMemoryCaseDB()
    add(db, "a", vec(1))
    add(db, "b", vec(99), lat=34.0152)  # a different problem a few metres away
    ids = {process_report(db, r, now=NOW)["case_id"] for r in ("a", "b")}
    assert len(ids) == 2


def test_same_meaning_but_far_away_does_not_join():
    db = InMemoryCaseDB()
    add(db, "a", vec(1))
    add(db, "b", vec(1, 2, 0.1), lat=34.0300)  # about 1.6 km away
    assert len({process_report(db, r, now=NOW)["case_id"] for r in ("a", "b")}) == 2


def test_same_meaning_outside_the_time_window_does_not_join():
    db = InMemoryCaseDB()
    add(db, "a", vec(1), created="2026-11-01T08:00:00Z")
    add(db, "b", vec(1, 2, 0.1), created="2026-12-10T08:00:00Z")
    assert len({process_report(db, r, now=NOW)["case_id"] for r in ("a", "b")}) == 2


def test_a_resolved_case_is_not_reopened_by_a_new_report():
    db = InMemoryCaseDB()
    add(db, "a", vec(1))
    add(db, "b", vec(1, 2, 0.1), created="2026-12-11T08:00:00Z")
    first = process_report(db, "a", now=NOW)
    db.update_case(first["case_id"], {"status": "resolved"})
    second = process_report(db, "b", now=NOW)
    assert second["action"] == "created" and second["case_id"] != first["case_id"]


def test_officer_decisions_are_kept_when_a_report_joins():
    db = InMemoryCaseDB()
    add(db, "a", vec(1), category="road_damage")
    add(db, "b", vec(1, 2, 0.1), category="other", created="2026-12-11T08:00:00Z")
    first = process_report(db, "a", now=NOW)
    db.update_case(first["case_id"], {"status": "assigned", "department": "sanitation"})
    process_report(db, "b", now=NOW)
    case = db.get_case(first["case_id"])
    assert case["status"] == "assigned" and case["department"] == "sanitation"
    assert case["report_count"] == 2


def test_processing_the_same_report_twice_changes_nothing():
    db = InMemoryCaseDB()
    add(db, "a", vec(1))
    first = process_report(db, "a", now=NOW)
    again = process_report(db, "a", now=NOW)
    assert again["action"] == "already_in_case" and again["case_id"] == first["case_id"]
    assert len(db.cases) == 1


def test_report_without_ai_result_is_skipped():
    db = InMemoryCaseDB()
    add(db, "a", vec(1), ai=False)
    assert process_report(db, "a", now=NOW)["action"] == "skipped"
    assert db.cases == {}


def test_missing_embedding_is_made_on_the_fly():
    db = InMemoryCaseDB()
    add(db, "a", vec(1))
    db.reports["a"]["embedding"] = None
    res = process_report(db, "a", embed=lambda texts: [vec(1, dim=32) for _ in texts], now=NOW)
    assert res["action"] == "created" and db.reports["a"]["embedding"].startswith("[")


def test_a_failed_link_does_not_leave_an_empty_case():
    class Broken(InMemoryCaseDB):
        def link(self, *a):
            raise RuntimeError("link failed")

    db = Broken()
    add(db, "a", vec(1))
    with pytest.raises(RuntimeError):
        process_report(db, "a", now=NOW)
    assert db.cases == {}


def test_urgency_rules_are_explainable_and_capped():
    score, reasons = urgency(5, 20, 30)
    assert score == 89 and reasons == ["severity 5 of 5", "20 reports from the same place", "open for 30 days"]
    assert urgency(1, 1, 0) == (10, ["severity 1 of 5"])


def test_departments_cover_every_category():
    for cat in ["road_damage", "streetlight", "garbage", "water_leak", "sewerage", "public_facility",
                "environment", "other", "rescue_stranded", "medical", "food_water", "shelter", "road_blocked"]:
        assert department_for(cat)[0] in {"roads", "electricity", "sanitation", "water", "sewerage",
                                          "environment", "disaster_management", "other"}


def test_evaluate_counts_correct_split_and_wrong_merges():
    group_of = {"1": "A", "2": "A", "3": "B", "4": "B", "5": None, "6": None, "7": "C", "8": "C"}
    case_of = {"1": "x", "2": "x",            # group A: correct
               "3": "y", "4": "z",            # group B: split
               "5": "w", "6": "w",            # two ungrouped reports merged: wrong
               "7": "v", "8": "v"}            # group C: correct
    r = evaluate(group_of, case_of)
    assert r["correct"] == ["A", "C"] and r["split"] == ["B"]
    assert len(r["wrong_merges"]) == 1 and r["wrong_merges"][0]["has_ungrouped"]


def test_planted_groups_in_the_fixture_file_with_stand_in_embeddings():
    """Full run on the 35 fake reports. The embeddings here are stand-ins (same group = same direction),
    so this checks the logic, not Gemini. Gemini's result comes from scripts/case_intelligence/run_case_test.py."""
    items = json.loads(FIXTURE.read_text(encoding="utf-8"))
    db, group_of, seeds = InMemoryCaseDB(), {}, {}
    for i, it in enumerate(items):
        r, e = it["report"], it["expected"]
        g = e["duplicate_group"]
        seed = seeds.setdefault(g, len(seeds)) if g else 1000 + i
        emb = vec(seed, 5000 + i, 0.15) if g else vec(seed)
        add(db, r["id"], emb, lat=r["lat"], lng=r["lng"], created=r["created_at"],
            category=e["category"], severity=e["severity"])
        group_of[r["id"]] = g
    process_pending(db, list(group_of), now=NOW)
    result = evaluate(group_of, {rid: db.case_of_report(rid) for rid in group_of})
    assert len(result["correct"]) == 10 and result["wrong_merges"] == [] and result["split"] == []
    assert result["cases_total"] == 20  # 10 merged groups + 10 single reports
