"""LangGraph human-approval demo (Week 1, Member 3).

Flow: AI suggests a department -> workflow PAUSES -> officer approves or
rejects -> workflow continues. The AI only suggests; a human decides.
"""
from typing import Optional, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt


# 1. STATE: the data that travels through the workflow
class CaseState(TypedDict, total=False):
    case_id: str
    category: str
    summary: str
    status: str
    suggested_department: str
    department_reason: str
    decision: str  # "approve" or "reject"
    note: Optional[str]
    final_department: Optional[str]


# Mock "AI": a lookup table instead of a real LLM call (for now)
DEPARTMENT_BY_CATEGORY = {
    "road_damage": ("roads", "Pothole on a public road falls under the roads department."),
    "garbage": ("sanitation", "Uncollected garbage falls under the sanitation department."),
    "water_leak": ("water", "A leaking pipe falls under the water department."),
    "streetlight": ("electricity", "A broken streetlight falls under the electricity department."),
}


# 2. NODES: each one is a normal function that returns the fields it changes
def suggest_department(state: CaseState) -> dict:
    department, reason = DEPARTMENT_BY_CATEGORY.get(
        state["category"], ("other", "No matching department found.")
    )
    return {"suggested_department": department, "department_reason": reason}


def officer_review(state: CaseState) -> dict:
    # The workflow STOPS here until someone resumes it with a decision.
    decision = interrupt(
        {
            "question": "Approve the suggested department?",
            "case_id": state["case_id"],
            "summary": state["summary"],
            "suggested_department": state["suggested_department"],
            "reason": state["department_reason"],
        }
    )
    return {"decision": decision["action"], "note": decision.get("note")}


def mark_verified(state: CaseState) -> dict:
    return {"status": "verified", "final_department": state["suggested_department"]}


def mark_rejected(state: CaseState) -> dict:
    if not state.get("note"):
        raise ValueError("A note is required to reject a case")
    return {"status": "rejected"}


# 3. CONDITIONAL EDGE: choose the next node from the officer's decision
def route_after_review(state: CaseState) -> str:
    return "mark_verified" if state["decision"] == "approve" else "mark_rejected"


# 4. BUILD THE GRAPH
builder = StateGraph(CaseState)
builder.add_node("suggest_department", suggest_department)
builder.add_node("officer_review", officer_review)
builder.add_node("mark_verified", mark_verified)
builder.add_node("mark_rejected", mark_rejected)

builder.add_edge(START, "suggest_department")
builder.add_edge("suggest_department", "officer_review")
builder.add_conditional_edges(
    "officer_review",
    route_after_review,
    {"mark_verified": "mark_verified", "mark_rejected": "mark_rejected"},
)
builder.add_edge("mark_verified", END)
builder.add_edge("mark_rejected", END)

# The checkpointer stores the paused state so we can resume later
graph = builder.compile(checkpointer=InMemorySaver())


# 5. DEMO: run once to the pause, then resume as the officer
def run_demo(title: str, thread_id: str, action: str, note: Optional[str] = None) -> None:
    print(f"\n=== {title} ===")
    config = {"configurable": {"thread_id": thread_id}}

    first = graph.invoke(
        {
            "case_id": "9c1e7b44-3333-4d5e-b7a8-2f3e4d5c6b7a",
            "category": "road_damage",
            "summary": "Large pothole on a main road causing bike slips.",
            "status": "reported",
        },
        config,
    )
    paused_with = [item.value for item in first["__interrupt__"]]
    print("Workflow paused. Waiting at node:", graph.get_state(config).next)
    print("Shown to officer:", paused_with[0])

    print(f"Officer decision: {action}")
    final = graph.invoke(Command(resume={"action": action, "note": note}), config)
    print("Workflow finished.")
    print("  status:", final["status"])
    print("  final_department:", final.get("final_department"))
    print("  note:", final.get("note"))


if __name__ == "__main__":
    run_demo("Demo 1: officer approves", "demo-approve", "approve")
    run_demo(
        "Demo 2: officer rejects",
        "demo-reject",
        "reject",
        note="Duplicate of an already closed case",
    )