"""Small helpers shared by the report and upload endpoints."""
import uuid

from shared.auth import CurrentUser
from shared.errors import ApiError

CAN_SUBMIT = {"citizen", "admin"}


def require_uuid(user: CurrentUser) -> str:
    """The caller's id must be a UUID, because the database column is a uuid."""
    try:
        return str(uuid.UUID(user.id))
    except ValueError:
        raise ApiError("invalid_user_id", "X-User-Id must be a UUID", 400)
