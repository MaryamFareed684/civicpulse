"""Case creation (Member 2, Week 2, task 4).

When a report has an AIResult, process_report() either
  * adds the report to an existing OPEN case that is about the same problem, or
  * creates a new case.
"The same problem" means: similar meaning (embedding), close on the map, and sent within
a time window. The numbers below are the starting values from the Week 1 test.

The case fields follow contracts.md section 5. Urgency and department are simple rules in
code (explainable and testable); the AI only suggests, an officer decides.
"""
import math
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Callable, List, Optional

# ---- starting values (change them here, in one place) ----
THRESHOLD = 0.85     # text similarity needed (0 to 1). Week 1 test: 0.85 was best.
RADIUS_M = 150.0     # reports must be within this many metres
WINDOW_DAYS = 14     # and sent within this many days of each other

OPEN_STATUSES = {"reported", "verified", "assigned", "in_progress"}  # a resolved or rejected case is closed

CATEGORY_TO_DEPARTMENT = {
    "road_damage": ("roads", "Damaged roads fall under the roads department."),
    "streetlight": ("electricity", "Streetlights fall under the electricity department."),
    "garbage": ("sanitation", "Uncollected garbage falls under the sanitation department."),
    "water_leak": ("water", "Water leaks and supply problems fall under the water department."),
    "sewerage": ("sewerage", "Sewers, drains and manholes fall under the sewerage department."),
    "public_facility": ("other", "Public facilities such as parks have no dedicated department yet, so an officer should assign one."),
    "environment": ("environment", "Waste burning and pollution fall under the environment department."),
    "other": ("other", "The problem does not clearly fit a department, so an officer should assign one."),
}
for _c in ("rescue_stranded", "medical", "food_water", "shelter", "road_blocked"):
    CATEGORY_TO_DEPARTMENT[_c] = ("disaster_management", "Flood and rescue requests fall under disaster management.")


def parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def to_z(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def department_for(category: str):
    return CATEGORY_TO_DEPARTMENT.get(category, CATEGORY_TO_DEPARTMENT["other"])


def urgency(max_severity: int, report_count: int, days_open: float):
    """Score 0-100 from clear rules. Returns (score, reasons)."""
    days = max(0, int(days_open))
    points = max_severity * 10                      # severity: up to 50
    points += min(report_count - 1, 5) * 5          # repeat reports: up to 25
    points += min(days, 7) * 2                      # time open: up to 14
    reasons = [f"severity {max_severity} of 5"]
    if report_count > 1:
        reasons.append(f"{report_count} reports from the same place")
    if days >= 1:
        reasons.append(f"open for {days} days")
    return min(100, points), reasons


def summarize(members: List[dict], now: datetime) -> dict:
    """The case fields that come from its reports. members = [{"report": ..., "ai": ...}]."""
    cats = Counter(m["ai"]["category"] for m in members)
    top = max(cats, key=lambda c: (cats[c], max(m["ai"]["severity"] for m in members if m["ai"]["category"] == c)))
    max_sev = max(m["ai"]["severity"] for m in members)
    first = min(parse_time(m["report"]["created_at"]) for m in members)
    score, reasons = urgency(max_sev, len(members), (now - first).total_seconds() / 86400)
    dept, why = department_for(top)
    return {
        "module": members[0]["report"]["module"],
        "category": top,
        "urgency_score": score,
        "urgency_reasons": reasons,
        "department": dept,
        "department_reason": why,
        "report_count": len(members),
        "lat": round(sum(m["report"]["lat"] for m in members) / len(members), 6),
        "lng": round(sum(m["report"]["lng"] for m in members) / len(members), 6),
    }


def process_report(db, report_id: str, embed: Optional[Callable[[List[str]], List[List[float]]]] = None,
                   now: Optional[datetime] = None, threshold: float = THRESHOLD,
                   radius_m: float = RADIUS_M, window_days: int = WINDOW_DAYS) -> dict:
    """Put one report into a case. Safe to call twice for the same report."""
    now = now or datetime.now(timezone.utc)
    report = db.get_report(report_id)
    if report is None:
        raise ValueError(f"No report with id {report_id}")
    ai = db.get_ai_result(report_id)
    if ai is None:
        return {"action": "skipped", "reason": "no AIResult yet", "report_id": report_id}

    existing = db.case_of_report(report_id)
    if existing:
        return {"action": "already_in_case", "case_id": existing, "report_id": report_id}

    if not report.get("embedding"):
        if embed is None:
            raise ValueError("Report has no embedding yet and no embed function was given")
        from cases.embeddings import to_pgvector
        report["embedding"] = to_pgvector(embed([report.get("text") or ai["summary"]])[0])
        db.save_embedding(report_id, report["embedding"])

    since = to_z(parse_time(report["created_at"]) - timedelta(days=window_days))
    matches = db.match_reports(report["embedding"], report["lat"], report["lng"], report["module"],
                               radius_m, since, threshold, report_id)

    target, similarity = None, None
    for m in sorted((m for m in matches if m.get("case_id")), key=lambda m: -m["similarity"]):
        case = db.get_case(m["case_id"])
        if case and case["status"] in OPEN_STATUSES:
            target, similarity = case, m["similarity"]
            break

    if target is None:
        fields = summarize([{"report": report, "ai": ai}], now)
        fields.update({"status": "reported", "assigned_to": None, "resolution": None,
                       "created_at": report["created_at"]})
        case_id = db.create_case(fields)
        try:
            db.link(case_id, report_id, None)
        except Exception:
            db.delete_case(case_id)  # do not leave an empty case behind
            raise
        return {"action": "created", "case_id": case_id, "report_id": report_id}

    db.link(target["id"], report_id, similarity)
    fields = summarize(db.members(target["id"]), now)
    if target["status"] != "reported":
        # an officer has already looked at it: keep their category and department
        for key in ("category", "department", "department_reason"):
            fields.pop(key)
    db.update_case(target["id"], fields)
    return {"action": "joined", "case_id": target["id"], "report_id": report_id, "similarity": similarity}


def process_pending(db, report_ids: List[str], **kwargs) -> List[dict]:
    """Process reports in the order they were sent (oldest first)."""
    reports = [db.get_report(r) for r in report_ids]
    order = sorted((r for r in reports if r), key=lambda r: r["created_at"])
    return [process_report(db, r["id"], **kwargs) for r in order]
