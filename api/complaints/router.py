"""Status-change endpoint (Member 3), contracts.md sections 6, 7 and 10."""
import uuid
from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from shared.auth import CurrentUser, get_current_user
from shared.errors import ApiError
from shared.status_rules import check_transition
from shared.store import get_store, utc_now

router = APIRouter()


class TransitionRequest(BaseModel):
    to_status: str
    note: Optional[str] = None
    assigned_to: Optional[str] = None  # only used when moving to "assigned"


@router.post("/cases/{case_id}/transition")
def transition_case(
    case_id: str,
    body: TransitionRequest,
    user: CurrentUser = Depends(get_current_user),
    store=Depends(get_store),
):
    case = store.get_case(case_id)
    if case is None:
        raise ApiError("case_not_found", f"No case with id {case_id}", 404)

    from_status = case["status"]

    # Only a move TO "assigned" may set the assignee. For every other move the
    # stored assignee stays, so a volunteer cannot sneak in their own id.
    if body.to_status == "assigned":
        new_assigned_to = body.assigned_to or case["assigned_to"]
    else:
        new_assigned_to = case["assigned_to"]

    resolution = case.get("resolution") or {}

    # Raises TransitionError (with the right code and HTTP status) if not allowed
    check_transition(
        from_status=from_status,
        to_status=body.to_status,
        actor_role=user.role,
        actor_id=user.id,
        module=case["module"],
        assigned_to=new_assigned_to,
        note=body.note,
        after_photo_url=resolution.get("after_photo_url"),
    )

    now = utc_now()
    updates = {"status": body.to_status, "updated_at": now}
    if body.to_status == "assigned":
        updates["assigned_to"] = new_assigned_to
    if body.to_status == "resolved":
        updates["resolved_at"] = now
    if from_status == "resolved":  # reopened
        updates["resolved_at"] = None

    # expected_status makes the update fail if someone else changed the case
    # between our read above and this write
    updated_case = store.update_case(case_id, updates, expected_status=from_status)
    if updated_case is None:
        raise ApiError(
            "invalid_status_transition",
            "This case was just changed by someone else. Reload it and try again",
            409,
        )

    event = {
        "id": str(uuid.uuid4()),
        "case_id": case_id,
        "from_status": from_status,
        "to_status": body.to_status,
        "actor_id": user.id,
        "actor_role": user.role,
        "note": body.note,
        "created_at": now,
    }
    try:
        store.add_event(event)
    except ApiError:
        # Best effort: put the case back, so status and history never disagree
        try:
            store.update_case(
                case_id,
                {
                    "status": from_status,
                    "assigned_to": case["assigned_to"],
                    "resolved_at": case["resolved_at"],
                },
            )
        except ApiError:
            pass
        raise

    return {"case": updated_case, "event": event}


@router.get("/cases/{case_id}/events")
def get_case_events(
    case_id: str,
    user: CurrentUser = Depends(get_current_user),
    store=Depends(get_store),
):
    """The history of a case, oldest first (contracts.md section 6)."""
    case = store.get_case(case_id)
    if case is None:
        raise ApiError("case_not_found", f"No case with id {case_id}", 404)

    can_see = user.role in ("officer", "admin") or (
        user.role == "volunteer"
        and case["module"] == "emergency"
        and case["assigned_to"] == user.id
    )
    # Citizens will get a trimmed view (status history only, no actor ids or
    # internal notes) in Week 3, once cases can be linked to who reported them.
    if not can_see:
        raise ApiError(
            "forbidden_role", "Your role cannot see the history of this case", 403
        )

    return {"case_id": case_id, "events": store.list_events(case_id)}


@router.get("/me")
def who_am_i(user: CurrentUser = Depends(get_current_user)):
    """Who is logged in? The web app uses this to decide which buttons to show."""
    return {"id": user.id, "role": user.role}
