"""Status transition rules (contracts.md v1.1, section 7).

Pure logic: no database, no web framework. The endpoint, the LangGraph
workflow and the UI all call check_transition() so the rules live in one place.
"""
from typing import List, Optional


class TransitionError(Exception):
    """A rejected status change. Maps to the contract's error format."""

    def __init__(self, code: str, message: str, status_code: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code

    def to_dict(self) -> dict:
        return {"error": {"code": self.code, "message": self.message}}


# (from_status, to_status) -> who may do it and what must be present
RULES = {
    ("reported", "verified"): {"roles": {"officer", "admin"}},
    ("reported", "rejected"): {"roles": {"officer", "admin"}, "note": True},
    ("rejected", "reported"): {"roles": {"admin"}, "note": True},
    ("verified", "assigned"): {"roles": {"officer", "admin"}, "assignee": True},
    ("assigned", "in_progress"): {"roles": {"officer", "admin", "volunteer"}},
    ("in_progress", "resolved"): {"roles": {"officer", "admin"}, "photo": True},
    ("resolved", "in_progress"): {"roles": {"officer", "admin"}, "note": True},
}


def check_transition(
    *,
    from_status: str,
    to_status: str,
    actor_role: str,
    actor_id: str,
    module: str,
    assigned_to: Optional[str],
    note: Optional[str],
    after_photo_url: Optional[str],
) -> None:
    """Return None if the move is allowed, otherwise raise TransitionError.

    `assigned_to` is the assignee the case will have after this move
    (the value sent in the request, or the one already stored).
    """
    rule = RULES.get((from_status, to_status))
    if rule is None:
        raise TransitionError(
            "invalid_status_transition",
            f"Cannot move from {from_status} to {to_status}",
            409,
        )

    if actor_role not in rule["roles"]:
        raise TransitionError(
            "forbidden_role",
            f"Role '{actor_role}' cannot move a case from {from_status} to {to_status}",
            403,
        )

    # A volunteer may only work on emergency cases assigned to them
    if actor_role == "volunteer":
        if module != "emergency":
            raise TransitionError(
                "forbidden_role", "Volunteers can only update emergency cases", 403
            )
        if assigned_to != actor_id:
            raise TransitionError(
                "forbidden_role", "Volunteers can only update cases assigned to them", 403
            )

    if rule.get("note") and not (note and note.strip()):
        raise TransitionError(
            "note_required", f"A note is required to move from {from_status} to {to_status}"
        )
    if rule.get("assignee") and not assigned_to:
        raise TransitionError(
            "assigned_to_required", "assigned_to is required to move a case to assigned"
        )
    if rule.get("photo") and not after_photo_url:
        raise TransitionError(
            "after_photo_required", "An after photo is required to mark a case resolved"
        )


def allowed_targets(from_status: str, actor_role: str, module: str) -> List[str]:
    """Which statuses this role could move to (used to decide which buttons to show).

    Only checks status and role. check_transition() still checks notes, assignee, photo.
    """
    targets = []
    for (src, dst), rule in RULES.items():
        if src != from_status or actor_role not in rule["roles"]:
            continue
        if actor_role == "volunteer" and module != "emergency":
            continue
        targets.append(dst)
    return sorted(targets)
