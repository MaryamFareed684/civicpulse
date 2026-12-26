"""Supabase Storage: where uploaded photos and voice notes are kept.

The API uploads the files itself with the SECRET key, so the browser never gets
permission to write to the bucket. The bucket is public for reading, so every
file has a public web address.
"""
import logging
import os
from typing import Optional
from urllib.parse import quote

import httpx

from shared.errors import ApiError

log = logging.getLogger("civicpulse.reports")

BUCKET = "reports"


def public_prefix(supabase_url: str) -> str:
    return f"{supabase_url.rstrip('/')}/storage/v1/object/public/{BUCKET}/"


class SupabaseStorage:
    def __init__(self, url: str, secret_key: str, transport=None, timeout: float = 30.0) -> None:
        self.url = url.rstrip("/")
        headers = {"apikey": secret_key}
        if secret_key.startswith("eyJ"):  # old-style JWT keys also need this header
            headers["Authorization"] = f"Bearer {secret_key}"
        self.client = httpx.Client(headers=headers, timeout=timeout, transport=transport)

    def upload(self, path: str, data: bytes, mime: str) -> str:
        """Store one file and return its public web address."""
        target = f"{self.url}/storage/v1/object/{BUCKET}/{quote(path)}"
        try:
            response = self.client.post(target, content=data, headers={"Content-Type": mime, "x-upsert": "false"})
        except httpx.HTTPError as e:
            log.error("Storage upload failed (%s): %s", path, e)
            raise ApiError("upload_failed", "The file could not be saved. Please try again.", 502)
        if response.status_code >= 400:
            log.error("Storage upload returned %s for %s: %s", response.status_code, path, response.text[:300])
            raise ApiError("upload_failed", "The file could not be saved. Please try again.", 502)
        return public_prefix(self.url) + quote(path)


_storage: Optional[SupabaseStorage] = None


def get_storage() -> SupabaseStorage:
    global _storage
    if _storage is None:
        from reports.analysis import load_env

        load_env()
        url = os.getenv("SUPABASE_URL", "").strip()
        key = os.getenv("SUPABASE_SECRET_KEY", "").strip()
        if not (url and key):
            raise ApiError("storage_not_configured",
                           "File uploads need SUPABASE_URL and SUPABASE_SECRET_KEY in .env", 503)
        _storage = SupabaseStorage(url, key)
    return _storage
