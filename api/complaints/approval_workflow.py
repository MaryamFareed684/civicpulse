"""The human-approval workflow, connected to the REAL API (Week 2, Member 3).

    AI suggests a department -> workflow PAUSES -> an officer decides ->
    the workflow changes the case through POST /cases/{id}/transition

Three rules this file follows:
1. The AI only suggests. The case is NOT touched until a human decides.
2. The status change goes through the API, so the API's rules (roles, notes,
   history) apply. The workflow does not repeat them.
3. The officer's login travels in the run's config, not in the saved state, so
   the token is never stored in the workflow's memory.
"""
from typing import Optional, TypedDict

import httpx
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt


class ApiCallError(Exception):
    def __init__(self, code: str, message: str, status_code: int):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


class ApiClient:
    """Talks to our own API. `http` can be a real httpx.Client(base_url=...)
    or FastAPI's TestClient (that is how the tests run without a server)."""

    def __init__(self, http: httpx.Client):
        self.http = http

    @staticmethod
    def headers_for(credentials: dict) -> dict:
        # {"token": "..."} after a real login, or {"user_id", "role"} in dev mode
        if credentials.get("token"):
            return {"Authorization": f"Bearer {credentials['token']}"}
        return {"X-User-Id": credentials["user_id"], "X-User-Role": credentials["role"]}

    def transition(self, case_id: str, to_status: str, note: Optional[str], credentials: dict) -> dict:
        body = {"to_status": to_status}
        if note:
            body["note"] = note
        res = self.http.post(
            f"/cases/{case_id}/transition", json=body, headers=self.headers_for(credentials)
        )
        if res.status_code != 200:
            code, message = "unexpected_response", res.text[:200]
            try:
                err = res.json()["error"]
                code, message = err["code"], err["message"]
            except (ValueError, KeyError, TypeError):
                pass
            raise ApiCallError(code, message, res.status_code)
        return res.json()


class ReviewState(TypedDict, total=False):
    case_id: str
    category: str
    summary: str
    suggested_department: str
    department_reason: str
    decision: str  # "approve" or "reject"
    note: Optional[str]
    final_status: Optional[str]
    error: Optional[str]


# Mock "AI": a lookup table. Swap this node for a real LLM call later;
# the rest of the graph does not change.
DEPARTMENT_BY_CATEGORY = {
    "road_damage": ("roads", "Pothole on a public road falls under the roads department."),
    "garbage": ("sanitation", "Uncollected garbage falls under the sanitation department."),
    "water_leak": ("water", "A leaking pipe falls under the water department."),
    "streetlight": ("electricity", "A broken streetlight falls under the electricity department."),
}


def build_graph(api: ApiClient):
    def suggest_department(state: ReviewState) -> dict:
        department, reason = DEPARTMENT_BY_CATEGORY.get(
            state["category"], ("other", "No matching department found.")
        )
        return {"suggested_department": department, "department_reason": reason}

    def officer_review(state: ReviewState) -> dict:
        # The workflow STOPS here until an officer decides. Code before
        # interrupt() runs again on resume, so it must have no side effects.
        decision = interrupt(
            {
                "question": "Approve the suggested department?",
                "case_id": state["case_id"],
                "summary": state["summary"],
                "suggested_department": state["suggested_department"],
                "reason": state["department_reason"],
            }
        )
        if decision.get("action") not in ("approve", "reject"):
            raise ValueError("action must be 'approve' or 'reject'")
        return {"decision": decision["action"], "note": decision.get("note")}

    def apply_decision(to_status: str, state: ReviewState, config: RunnableConfig) -> dict:
        credentials = config["configurable"]["credentials"]
        try:
            result = api.transition(state["case_id"], to_status, state.get("note"), credentials)
            return {"final_status": result["case"]["status"], "error": None}
        except ApiCallError as exc:
            # e.g. forbidden_role, note_required, invalid_status_transition
            return {"final_status": None, "error": f"{exc.code}: {exc.message}"}

    def approve_case(state: ReviewState, config: RunnableConfig) -> dict:
        return apply_decision("verified", state, config)

    def reject_case(state: ReviewState, config: RunnableConfig) -> dict:
        return apply_decision("rejected", state, config)

    def route_after_review(state: ReviewState) -> str:
        return "approve_case" if state["decision"] == "approve" else "reject_case"

    builder = StateGraph(ReviewState)
    builder.add_node("suggest_department", suggest_department)
    builder.add_node("officer_review", officer_review)
    builder.add_node("approve_case", approve_case)
    builder.add_node("reject_case", reject_case)
    builder.add_edge(START, "suggest_department")
    builder.add_edge("suggest_department", "officer_review")
    builder.add_conditional_edges(
        "officer_review",
        route_after_review,
        {"approve_case": "approve_case", "reject_case": "reject_case"},
    )
    builder.add_edge("approve_case", END)
    builder.add_edge("reject_case", END)
    return builder.compile(checkpointer=InMemorySaver())


def _config(thread_id: str, credentials: dict) -> dict:
    return {"configurable": {"thread_id": thread_id, "credentials": credentials}}


def start_review(graph, thread_id: str, case_id: str, category: str, summary: str, credentials: dict) -> dict:
    """Run until the pause. Returns what the officer is shown."""
    first = graph.invoke(
        {"case_id": case_id, "category": category, "summary": summary},
        _config(thread_id, credentials),
    )
    return first["__interrupt__"][0].value


def finish_review(graph, thread_id: str, action: str, note: Optional[str], credentials: dict) -> dict:
    """The officer's decision goes in; the workflow continues and calls the API."""
    return graph.invoke(
        Command(resume={"action": action, "note": note}), _config(thread_id, credentials)
    )
