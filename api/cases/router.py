"""Case endpoints (Member 2): GET /cases and GET /cases/{id}. contracts.md sections 5 and 10.

Who may see what (docs/roles.md):
  admin      every case
  officer    complaint cases
  volunteer  emergency cases assigned to them
  citizen    nothing here (a trimmed view of their own cases comes in Week 3)
"""
from typing import Optional

from fastapi import APIRouter, Depends, Query

from cases.reader import BBox, get_case_reader
from shared.auth import CurrentUser, get_current_user
from shared.errors import ApiError

router = APIRouter()

MODULES = {"complaint", "emergency"}
STATUSES = {"reported", "verified", "assigned", "in_progress", "resolved", "rejected"}
DEPARTMENTS = {"roads", "sanitation", "water", "electricity", "sewerage", "environment",
               "disaster_management", "other"}
CATEGORIES = {"road_damage", "streetlight", "garbage", "water_leak", "sewerage", "public_facility",
              "environment", "other", "rescue_stranded", "medical", "food_water", "shelter", "road_blocked"}


def check_choice(name: str, value: Optional[str], allowed: set) -> None:
    if value is not None and value not in allowed:
        raise ApiError("invalid_filter", f"'{value}' is not a valid {name}. Use one of: {', '.join(sorted(allowed))}", 400)


def parse_bbox(text: Optional[str]) -> Optional[BBox]:
    """bbox=min_lng,min_lat,max_lng,max_lat (the order used by GeoJSON and Leaflet's getBounds)."""
    if text is None:
        return None
    try:
        min_lng, min_lat, max_lng, max_lat = (float(p) for p in text.split(","))
    except ValueError:
        raise ApiError("invalid_filter", "bbox must be four numbers: min_lng,min_lat,max_lng,max_lat", 400)
    if not (-180 <= min_lng <= max_lng <= 180 and -90 <= min_lat <= max_lat <= 90):
        raise ApiError("invalid_filter", "bbox is outside the map or its minimum is larger than its maximum", 400)
    return (min_lng, min_lat, max_lng, max_lat)


def can_view_case(user: CurrentUser, case: dict) -> bool:
    if user.role == "admin":
        return True
    if user.role == "officer":
        return case["module"] == "complaint"
    if user.role == "volunteer":
        return case["module"] == "emergency" and case["assigned_to"] == user.id
    return False


@router.get("/cases")
def list_cases(
    module: Optional[str] = None,
    status: Optional[str] = None,
    category: Optional[str] = None,
    department: Optional[str] = None,
    bbox: Optional[str] = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    user: CurrentUser = Depends(get_current_user),
    reader=Depends(get_case_reader),
):
    """Cases, most urgent first. All filters are optional and can be combined."""
    check_choice("module", module, MODULES)
    check_choice("status", status, STATUSES)
    check_choice("department", department, DEPARTMENTS)
    check_choice("category", category, CATEGORIES)
    box = parse_bbox(bbox)

    assigned_to = None
    if user.role == "admin":
        pass
    elif user.role == "officer" and module in (None, "complaint"):
        module = "complaint"
    elif user.role == "volunteer" and module in (None, "emergency"):
        module, assigned_to = "emergency", user.id
    else:
        raise ApiError("forbidden_role", "Your role cannot list these cases", 403)

    cases = reader.list_cases(module=module, status=status, category=category, department=department,
                              bbox=box, assigned_to=assigned_to, limit=limit, offset=offset)
    return {"cases": cases}


@router.get("/cases/{case_id}")
def get_case(
    case_id: str,
    user: CurrentUser = Depends(get_current_user),
    reader=Depends(get_case_reader),
):
    """One case with the reports merged into it (each with its AIResult) and its history."""
    case = reader.get_case(case_id)
    if case is None:
        raise ApiError("case_not_found", f"No case with id {case_id}", 404)
    if not can_view_case(user, case):
        raise ApiError("forbidden_role", "Your role cannot see this case", 403)
    return {
        "case": case,
        "reports": reader.case_reports(case_id),
        "events": reader.list_events(case_id),
    }
