"""Put fixture reports into the database and save their embeddings (Week 2, task 3).

A fixture file is a list of {"report": {...}, "expected": {...}} (contracts.md section 11).
For each item we save the report, a stand-in AIResult built from "expected" (so cases can be
built before Member 1's real AI runs; model = "fixture"), and the report's embedding.
Running it twice is safe: rows are replaced, not duplicated.
"""
from typing import Callable, List

from cases.embeddings import to_pgvector

REPORT_COLUMNS = ["id", "module", "reporter_id", "text", "voice_url", "photo_urls",
                  "lat", "lng", "language", "emergency", "created_at"]


def ai_result_from_expected(report: dict, expected: dict) -> dict:
    text = (report.get("text") or "").strip()
    return {
        "report_id": report["id"],
        "category": expected["category"],
        "severity": expected["severity"],
        "summary": (text[:117] + "...") if len(text) > 120 else (text or "(no text)"),
        "extracted": expected.get("extracted"),
        "confidence": 1.0,
        "needs_human_review": False,
        "model": "fixture",
    }


def load_items(rest, items: List[dict], embed: Callable[[List[str]], List[List[float]]]) -> dict:
    reports = [{k: it["report"].get(k) for k in REPORT_COLUMNS} for it in items]
    for r in reports:
        r["photo_urls"] = r["photo_urls"] or []
    rest.upsert("reports", reports, on_conflict="id")  # reports first: ai_results points at them
    rest.upsert("ai_results", [ai_result_from_expected(it["report"], it["expected"]) for it in items],
                on_conflict="report_id")

    # embed only the reports that do not have an embedding yet
    ids = ",".join(r["id"] for r in reports)
    missing = rest.select("reports", select="id,text", id=f"in.({ids})", embedding="is.null")
    embedded = 0
    if missing:
        vectors = embed([(m["text"] or "") for m in missing])
        for row, vec in zip(missing, vectors):
            rest.patch("reports", {"id": f"eq.{row['id']}"}, {"embedding": to_pgvector(vec)})
            embedded += 1
    return {"reports": len(reports), "ai_results": len(items), "embedded_now": embedded}
