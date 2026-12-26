"""Tests for POST /uploads and the photo address check. Run from the api/ folder:  python -m pytest tests/test_uploads.py

No real storage is used: a fake storage records what would be uploaded.
"""
import json
import uuid

import httpx
import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from reports.router import get_analyzer, router
from reports.storage import SupabaseStorage, get_storage, public_prefix
from reports.store import InMemoryReportStore, get_report_store
from reports.uploads import detect_media_type, get_media_checker
from shared.errors import ApiError

SUPABASE_URL = "https://abc.supabase.co"
USER = str(uuid.uuid4())
OTHER = str(uuid.uuid4())

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 100
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 100
WEBM = b"\x1a\x45\xdf\xa3" + b"\x00" * 100
OGG = b"OggS" + b"\x00" * 100
M4A = b"\x00\x00\x00\x20ftypM4A " + b"\x00" * 100
MP3 = b"ID3\x03" + b"\x00" * 100
WAV = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 100


class FakeStorage:
    def __init__(self):
        self.saved = []

    def upload(self, path, data, mime):
        self.saved.append((path, data, mime))
        return f"{public_prefix(SUPABASE_URL)}{path}"


def headers(user_id=USER, role="citizen"):
    return {"X-User-Id": user_id, "X-User-Role": role}


def make_client(storage=None, real_media_check=False):
    app = FastAPI()

    @app.exception_handler(ApiError)
    async def handler(request: Request, exc: ApiError):
        return JSONResponse(status_code=exc.status_code, content=exc.to_dict())

    app.include_router(router)
    storage = storage or FakeStorage()
    store = InMemoryReportStore()
    app.dependency_overrides[get_storage] = lambda: storage
    app.dependency_overrides[get_report_store] = lambda: store
    app.dependency_overrides[get_analyzer] = lambda: (lambda report: (_ for _ in ()).throw(RuntimeError("skip")))
    if not real_media_check:
        app.dependency_overrides[get_media_checker] = lambda: (lambda url, user_id: True)
    return TestClient(app), storage


def upload(client, kind, content, name="x.jpg", mime="image/jpeg", anonymous=False, **kw):
    """Uploads as the default citizen, unless told otherwise."""
    if not anonymous and "headers" not in kw:
        kw["headers"] = headers()
    return client.post("/uploads", data={"kind": kind}, files={"file": (name, content, mime)}, **kw)


def error_code(response):
    return response.json()["error"]["code"]


# ------------------------------------------------------------------ what a file really is

@pytest.mark.parametrize("data, kind, expected", [
    (JPEG, "photo", "image/jpeg"), (PNG, "photo", "image/png"), (WEBP, "photo", "image/webp"),
    (WEBM, "voice", "audio/webm"), (OGG, "voice", "audio/ogg"), (M4A, "voice", "audio/mp4"),
    (MP3, "voice", "audio/mpeg"), (WAV, "voice", "audio/wav"),
    (b"\xff\xfb\x90\x00" + b"\x00" * 50, "voice", "audio/mpeg"),
    (b"just some text", "photo", None), (b"<html></html>", "photo", None),
    (JPEG, "voice", None), (WEBM, "photo", None), (b"", "photo", None),
])
def test_detect_media_type(data, kind, expected):
    assert detect_media_type(data, kind) == expected


# ------------------------------------------------------------------ POST /uploads

def test_photo_upload_is_stored_under_the_users_folder():
    client, storage = make_client()
    r = upload(client, "photo", JPEG)
    assert r.status_code == 201
    body = r.json()
    path, data, mime = storage.saved[0]
    assert path.startswith(f"{USER}/") and path.endswith(".jpg")
    uuid.UUID(path.split("/")[1].removesuffix(".jpg"))
    assert (data, mime) == (JPEG, "image/jpeg")
    assert body == {"url": public_prefix(SUPABASE_URL) + path, "kind": "photo",
                    "content_type": "image/jpeg", "size": len(JPEG)}


def test_voice_upload_works_and_the_browsers_claimed_type_is_ignored():
    client, storage = make_client()
    r = upload(client, "voice", WEBM, name="voice.webm", mime="audio/webm;codecs=opus")
    assert r.status_code == 201
    assert storage.saved[0][2] == "audio/webm" and storage.saved[0][0].endswith(".webm")


def test_a_text_file_renamed_to_jpg_is_refused():
    client, storage = make_client()
    r = upload(client, "photo", b"not an image at all", name="evil.jpg", mime="image/jpeg")
    assert r.status_code == 415 and error_code(r) == "unsupported_file"
    assert storage.saved == []


def test_a_voice_file_sent_as_a_photo_is_refused():
    client, _ = make_client()
    assert upload(client, "photo", WEBM).status_code == 415
    assert upload(client, "voice", JPEG).status_code == 415


def test_empty_and_too_large_files_are_refused():
    client, storage = make_client()
    r = upload(client, "photo", b"")
    assert r.status_code == 422 and error_code(r) == "invalid_upload"
    big = JPEG + b"\x00" * (10 * 1024 * 1024)
    r = upload(client, "photo", big)
    assert r.status_code == 413 and error_code(r) == "file_too_large"
    assert storage.saved == []


def test_kind_must_be_photo_or_voice():
    client, _ = make_client()
    r = upload(client, "video", JPEG)
    assert r.status_code == 422 and error_code(r) == "invalid_upload"


def test_uploads_need_login_and_the_right_role():
    client, _ = make_client()
    assert upload(client, "photo", JPEG, anonymous=True).status_code == 401
    r = upload(client, "photo", JPEG, headers=headers(role="officer"))
    assert r.status_code == 403 and error_code(r) == "forbidden"
    r = upload(client, "photo", JPEG, headers=headers(user_id="abc"))
    assert r.status_code == 400 and error_code(r) == "invalid_user_id"


def test_a_missing_file_is_a_422():
    client, _ = make_client()
    assert client.post("/uploads", data={"kind": "photo"}, headers=headers()).status_code == 422


# ------------------------------------------------------------------ the storage itself

def test_supabase_storage_sends_the_file_and_returns_the_public_address():
    seen = []

    def handler(request: httpx.Request):
        seen.append(request)
        return httpx.Response(200, json={"Key": "reports/x"})

    storage = SupabaseStorage(SUPABASE_URL, "sb_secret_test", transport=httpx.MockTransport(handler))
    url = storage.upload(f"{USER}/a b.jpg", JPEG, "image/jpeg")
    req = seen[0]
    assert req.method == "POST"
    assert req.url.raw_path.decode() == f"/storage/v1/object/reports/{USER}/a%20b.jpg"
    assert req.headers["apikey"] == "sb_secret_test" and "authorization" not in req.headers
    assert req.headers["content-type"] == "image/jpeg" and req.headers["x-upsert"] == "false"
    assert req.content == JPEG
    assert url == f"{SUPABASE_URL}/storage/v1/object/public/reports/{USER}/a%20b.jpg"


@pytest.mark.parametrize("failure", [httpx.Response(403, json={"message": "secret details"}), httpx.ConnectError("down")])
def test_storage_failures_become_a_clean_error(failure):
    def handler(request):
        if isinstance(failure, Exception):
            raise failure
        return failure

    storage = SupabaseStorage(SUPABASE_URL, "k", transport=httpx.MockTransport(handler))
    with pytest.raises(ApiError) as info:
        storage.upload("a/b.jpg", JPEG, "image/jpeg")
    assert info.value.code == "upload_failed" and info.value.status_code == 502
    assert "secret details" not in info.value.message


def test_uploads_say_so_when_storage_is_not_configured(monkeypatch):
    import reports.storage as storage_module

    monkeypatch.setattr("reports.analysis.load_env", lambda: None)
    monkeypatch.setattr(storage_module, "_storage", None)
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SECRET_KEY", raising=False)
    with pytest.raises(ApiError) as info:
        get_storage()
    assert info.value.code == "storage_not_configured" and info.value.status_code == 503


# ------------------------------------------------------------------ only my own uploads can be attached

def good_body(**changes):
    body = {"text": "Pothole", "lat": 34.0151, "lng": 71.5249, "language": "en"}
    body.update(changes)
    return body


@pytest.fixture
def real_check(monkeypatch):
    monkeypatch.setattr("reports.analysis.load_env", lambda: None)
    monkeypatch.setenv("SUPABASE_URL", SUPABASE_URL)


def test_a_report_may_only_use_files_the_user_uploaded(real_check):
    client, _ = make_client(real_media_check=True)
    mine = upload(client, "photo", JPEG, headers=headers()).json()["url"]
    voice = upload(client, "voice", WEBM, headers=headers()).json()["url"]
    r = client.post("/reports", json=good_body(photo_urls=[mine], voice_url=voice), headers=headers())
    assert r.status_code == 201

    theirs = upload(client, "photo", JPEG, headers=headers(user_id=OTHER)).json()["url"]
    for bad in (theirs, "https://evil.example/tracking.jpg", f"{SUPABASE_URL}/storage/v1/object/public/other/{USER}/a.jpg"):
        r = client.post("/reports", json=good_body(photo_urls=[bad]), headers=headers())
        assert r.status_code == 422 and error_code(r) == "invalid_report" and "uploaded through CivicPulse" in r.json()["error"]["message"]
    r = client.post("/reports", json=good_body(voice_url="https://evil.example/v.webm"), headers=headers())
    assert r.status_code == 422 and "voice_url" in r.json()["error"]["message"]


def test_without_a_storage_address_any_web_address_is_accepted(monkeypatch):
    monkeypatch.setattr("reports.analysis.load_env", lambda: None)
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    assert get_media_checker()("https://x.example/a.jpg", USER) is True
