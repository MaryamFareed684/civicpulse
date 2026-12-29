"""What the case logic needs from the database, in two versions with the same methods:
SupabaseCaseDB (the real one, over REST) and InMemoryCaseDB (for tests, no network)."""
import math
import uuid
from typing import List, Optional

REPORT_COLUMNS = "id,module,reporter_id,text,voice_url,photo_urls,lat,lng,language,emergency,created_at"
AI_COLUMNS = "report_id,category,severity,summary,extracted,confidence,needs_human_review,model,created_at"


def _in(values) -> str:
    return "in.(" + ",".join(values) + ")"


class SupabaseCaseDB:
    def __init__(self, rest):
        self.rest = rest

    def get_report(self, report_id: str) -> Optional[dict]:
        rows = self.rest.select("reports", select=REPORT_COLUMNS + ",embedding", id=f"eq.{report_id}", limit="1")
        return rows[0] if rows else None

    def get_ai_result(self, report_id: str) -> Optional[dict]:
        rows = self.rest.select("ai_results", select=AI_COLUMNS, report_id=f"eq.{report_id}", limit="1")
        return rows[0] if rows else None

    def save_embedding(self, report_id: str, embedding: str) -> None:
        self.rest.patch("reports", {"id": f"eq.{report_id}"}, {"embedding": embedding})

    def case_of_report(self, report_id: str) -> Optional[str]:
        rows = self.rest.select("case_reports", select="case_id", report_id=f"eq.{report_id}", limit="1")
        return rows[0]["case_id"] if rows else None

    def match_reports(self, embedding, lat, lng, module, radius_m, since, threshold, exclude_id) -> List[dict]:
        return self.rest.rpc("match_reports", {
            "q_embedding": embedding, "q_lat": lat, "q_lng": lng, "q_module": module,
            "q_radius_m": radius_m, "q_since": since, "q_threshold": threshold, "q_exclude": exclude_id})

    def get_case(self, case_id: str) -> Optional[dict]:
        rows = self.rest.select("cases", id=f"eq.{case_id}", limit="1")
        return rows[0] if rows else None

    def create_case(self, fields: dict) -> str:
        return self.rest.insert("cases", [fields])[0]["id"]

    def update_case(self, case_id: str, fields: dict) -> None:
        self.rest.patch("cases", {"id": f"eq.{case_id}"}, fields)

    def delete_case(self, case_id: str) -> None:
        self.rest.delete("cases", {"id": f"eq.{case_id}"})

    def link(self, case_id: str, report_id: str, similarity: Optional[float]) -> None:
        self.rest.insert("case_reports", [{"case_id": case_id, "report_id": report_id, "similarity": similarity}])

    def members(self, case_id: str) -> List[dict]:
        ids = [r["report_id"] for r in self.rest.select("case_reports", select="report_id", case_id=f"eq.{case_id}")]
        if not ids:
            return []
        reports = self.rest.select("reports", select=REPORT_COLUMNS, id=_in(ids))
        ai = {a["report_id"]: a for a in self.rest.select("ai_results", select=AI_COLUMNS, report_id=_in(ids))}
        return [{"report": r, "ai": ai[r["id"]]} for r in reports if r["id"] in ai]


def _vec(value):
    if isinstance(value, str):
        value = [float(x) for x in value.strip("[]").split(",")]
    return value


def _haversine_m(lat1, lng1, lat2, lng2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lng2 - lng1) / 2) ** 2
    return 2 * 6371000.0 * math.asin(math.sqrt(a))


class InMemoryCaseDB:
    """Same methods, plain Python. Matching is done like match_reports() in case_intelligence.sql."""

    def __init__(self):
        self.reports, self.ai, self.cases, self.links = {}, {}, {}, {}  # links: report_id -> (case_id, similarity)

    def add(self, report: dict, ai: Optional[dict]):
        self.reports[report["id"]] = dict(report)
        if ai:
            self.ai[report["id"]] = dict(ai)

    def get_report(self, report_id):
        r = self.reports.get(report_id)
        return dict(r) if r else None

    def get_ai_result(self, report_id):
        return self.ai.get(report_id)

    def save_embedding(self, report_id, embedding):
        self.reports[report_id]["embedding"] = embedding

    def case_of_report(self, report_id):
        return self.links[report_id][0] if report_id in self.links else None

    def match_reports(self, embedding, lat, lng, module, radius_m, since, threshold, exclude_id):
        q = _vec(embedding)
        qn = math.sqrt(sum(x * x for x in q))
        out = []
        for r in self.reports.values():
            if not r.get("embedding") or r["id"] == exclude_id or r["module"] != module:
                continue
            if since and r["created_at"] < since:
                continue
            d = _haversine_m(lat, lng, r["lat"], r["lng"])
            v = _vec(r["embedding"])
            sim = sum(a * b for a, b in zip(q, v)) / (qn * math.sqrt(sum(x * x for x in v)))
            if d <= radius_m and sim >= threshold:
                out.append({"report_id": r["id"], "similarity": sim, "distance_m": d,
                            "created_at": r["created_at"], "case_id": self.case_of_report(r["id"])})
        return sorted(out, key=lambda m: -m["similarity"])[:10]

    def get_case(self, case_id):
        c = self.cases.get(case_id)
        return dict(c) if c else None

    def create_case(self, fields):
        case_id = str(uuid.uuid4())
        self.cases[case_id] = {"id": case_id, **fields}
        return case_id

    def update_case(self, case_id, fields):
        self.cases[case_id].update(fields)

    def delete_case(self, case_id):
        self.cases.pop(case_id, None)

    def link(self, case_id, report_id, similarity):
        self.links[report_id] = (case_id, similarity)

    def members(self, case_id):
        return [{"report": self.reports[r], "ai": self.ai[r]} for r, (c, _) in self.links.items() if c == case_id]
