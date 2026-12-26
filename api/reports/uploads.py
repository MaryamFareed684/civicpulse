"""POST /uploads: citizens send a photo or voice note, the API stores it.

The API checks what the file REALLY is (its first bytes), not what the browser
says, then saves it as <user id>/<random name> in the public "reports" bucket
and returns the public web address. The report then carries that address.
"""
import os
import uuid

from fastapi import APIRouter, Depends, File, Form, UploadFile

from reports.common import CAN_SUBMIT, require_uuid
from reports.storage import get_storage, public_prefix
from shared.auth import CurrentUser, get_current_user
from shared.errors import ApiError

router = APIRouter()

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # same as the bucket limit
EXTENSIONS = {
    "image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp",
    "audio/webm": ".webm", "audio/ogg": ".ogg", "audio/mp4": ".m4a",
    "audio/mpeg": ".mp3", "audio/wav": ".wav",
}


def detect_media_type(data: bytes, kind: str):
    """The real type of the file from its first bytes, or None if not allowed."""
    head = data[:16]
    if kind == "photo":
        if head.startswith(b"\xff\xd8\xff"):
            return "image/jpeg"
        if head.startswith(b"\x89PNG\r\n\x1a\n"):
            return "image/png"
        if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
            return "image/webp"
        return None
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return "audio/webm"
    if head.startswith(b"OggS"):
        return "audio/ogg"
    if head[4:8] == b"ftyp":
        return "audio/mp4"
    if head.startswith(b"ID3") or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0):
        return "audio/mpeg"
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return "audio/wav"
    return None


def get_media_checker():
    """Is this web address a file that THIS user uploaded through /uploads?

    When SUPABASE_URL is not set (no storage at all) any http(s) address passes,
    so the API can still be tried without a database.
    """
    def check(url: str, user_id: str) -> bool:
        from reports.analysis import load_env

        load_env()
        supabase_url = os.getenv("SUPABASE_URL", "").strip()
        if not supabase_url:
            return True
        return url.startswith(public_prefix(supabase_url) + user_id + "/")

    return check


@router.post("/uploads", status_code=201)
def upload_file(
    kind: str = Form(...),
    file: UploadFile = File(...),
    user: CurrentUser = Depends(get_current_user),
    storage=Depends(get_storage),
):
    if user.role not in CAN_SUBMIT:
        raise ApiError("forbidden", "Only citizens can upload files", 403)
    user_id = require_uuid(user)
    if kind not in ("photo", "voice"):
        raise ApiError("invalid_upload", "kind must be 'photo' or 'voice'", 422)

    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if not data:
        raise ApiError("invalid_upload", "The file is empty.", 422)
    if len(data) > MAX_UPLOAD_BYTES:
        raise ApiError("file_too_large", "The file is larger than 10 MB.", 413)
    mime = detect_media_type(data, kind)
    if mime is None:
        allowed = "a JPG, PNG or WebP photo" if kind == "photo" else "a WebM, OGG, MP4, MP3 or WAV recording"
        raise ApiError("unsupported_file", f"This file is not {allowed}.", 415)

    path = f"{user_id}/{uuid.uuid4()}{EXTENSIONS[mime]}"
    url = storage.upload(path, data, mime)
    return {"url": url, "kind": kind, "content_type": mime, "size": len(data)}
