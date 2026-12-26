"""Report endpoints (Member 1), contracts.md sections 3, 4 and 10.

POST /uploads               store one photo or voice note, returns its web address
POST /reports               submit a report (saved at once, AI analysis runs after)
GET  /reports/{id}          one report with its AIResult
GET  /my/reports            the logged-in user's reports, newest first
POST /reports/{id}/analyze  run the AI step again (officer or admin)

Response shape (our choice, the contract does not fix it):
    {"report": {...Report...}, "ai_result": {...AIResult...} or null}
ai_result is null until the AI step has finished, or if it failed.
"""
import logging
import uuid

from fastapi import APIRouter, BackgroundTasks, Body, Depends, Query
from pydantic import ValidationError

from reports.analysis import AnalysisConfigError, AnalysisSkipped, analyze_report
from reports.common import CAN_SUBMIT, require_uuid
from reports.schemas import ReportCreate, first_error_message
from reports.store import get_report_store, utc_now
from reports.uploads import get_media_checker, router as uploads_router
from shared.auth import CurrentUser, get_current_user
from shared.errors import ApiError

log = logging.getLogger("civicpulse.reports")
router = APIRouter()
router.include_router(uploads_router)  # POST /uploads

FULL_AI_VIEW = {"officer", "admin"}


def get_analyzer():
    """The function that turns a report into an AIResult (replaced in tests)."""
    return analyze_report


def view_ai_result(ai, role):
    """Officers and admins see everything. Everyone else sees only category and
    summary, so the reporter cannot learn how the review flag works."""
    if ai is None or role in FULL_AI_VIEW:
        return ai
    return {k: ai[k] for k in ("report_id", "category", "summary")}


def can_view(user: CurrentUser, report: dict) -> bool:
    if user.role in ("officer", "admin"):
        return True
    if user.role == "volunteer":
        return report["module"] == "emergency"
    return report["reporter_id"] == user.id


def load_report_for(user: CurrentUser, report_id: str, store) -> dict:
    try:
        uuid.UUID(report_id)
    except ValueError:
        raise ApiError("report_not_found", f"No report with id {report_id}", 404)
    report = store.get_report(report_id)
    if report is None:
        raise ApiError("report_not_found", f"No report with id {report_id}", 404)
    if not can_view(user, report):
        raise ApiError("forbidden", "You cannot see this report", 403)
    return report


def run_analysis(report: dict, store, analyzer) -> None:
    """Runs after the response is sent. A failure never loses the report."""
    try:
        store.save_ai_result(analyzer(report))
    except AnalysisSkipped as e:
        log.info("report %s: %s", report["id"], e)
    except AnalysisConfigError as e:
        log.warning("report %s not analysed: %s", report["id"], e)
    except Exception:
        log.exception("AI analysis failed for report %s", report["id"])


@router.post("/reports", status_code=201)
def create_report(
    background: BackgroundTasks,
    payload: dict = Body(...),
    user: CurrentUser = Depends(get_current_user),
    store=Depends(get_report_store),
    analyzer=Depends(get_analyzer),
    media_ok=Depends(get_media_checker),
):
    if user.role not in CAN_SUBMIT:
        raise ApiError("forbidden", "Only citizens can submit reports", 403)
    reporter_id = require_uuid(user)
    try:
        data = ReportCreate.model_validate(payload)
    except ValidationError as e:
        raise ApiError("invalid_report", first_error_message(e), 422)

    # Photos and the voice note must be files this user uploaded through /uploads
    if any(not media_ok(u, reporter_id) for u in data.photo_urls):
        raise ApiError("invalid_report", "photo_urls: photos must be uploaded through CivicPulse first", 422)
    if data.voice_url and not media_ok(data.voice_url, reporter_id):
        raise ApiError("invalid_report", "voice_url: the voice note must be uploaded through CivicPulse first", 422)

    report = {
        "id": str(uuid.uuid4()),
        "module": data.module,
        "reporter_id": reporter_id,  # always the logged-in user, never taken from the body
        "text": data.text,
        "voice_url": data.voice_url,
        "photo_urls": data.photo_urls,
        "lat": data.lat,
        "lng": data.lng,
        "language": data.language,
        "emergency": data.emergency.model_dump() if data.emergency else None,
        "created_at": utc_now(),
    }
    store.add_report(report)
    background.add_task(run_analysis, report, store, analyzer)
    return {"report": report, "ai_result": None}


@router.get("/reports/{report_id}")
def get_report(
    report_id: str,
    user: CurrentUser = Depends(get_current_user),
    store=Depends(get_report_store),
):
    report = load_report_for(user, report_id, store)
    ai = view_ai_result(store.get_ai_result(report["id"]), user.role)
    return {"report": report, "ai_result": ai}


@router.get("/my/reports")
def my_reports(
    limit: int = Query(default=50, ge=1, le=100),
    user: CurrentUser = Depends(get_current_user),
    store=Depends(get_report_store),
):
    reports = store.list_reports_for_reporter(require_uuid(user), limit)
    return {
        "reports": [
            {"report": r, "ai_result": view_ai_result(store.get_ai_result(r["id"]), user.role)}
            for r in reports
        ]
    }


@router.post("/reports/{report_id}/analyze")
def analyze_again(
    report_id: str,
    user: CurrentUser = Depends(get_current_user),
    store=Depends(get_report_store),
    analyzer=Depends(get_analyzer),
):
    if user.role not in FULL_AI_VIEW:
        raise ApiError("forbidden", "Only officers and admins can re-run the analysis", 403)
    report = load_report_for(user, report_id, store)
    try:
        result = analyzer(report)
    except AnalysisSkipped as e:
        raise ApiError("nothing_to_analyse", str(e), 422)
    except AnalysisConfigError as e:
        raise ApiError("analysis_not_configured", str(e), 503)
    except Exception:
        log.exception("AI analysis failed for report %s", report_id)
        raise ApiError("analysis_failed", "The AI model could not be reached. Try again in a minute.", 502)
    store.save_ai_result(result)
    return {"report": report, "ai_result": result}
