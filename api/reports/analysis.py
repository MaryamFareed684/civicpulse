"""AI step for reports (Member 1).

Takes one report (its text and, if there is one, its first photo), asks a
Gemini vision-language model what the problem is, and returns an AIResult as
described in section 4 of docs/contracts/contracts.md.

Used by the API (api/reports/router.py) and by the command line script
(scripts/reports_understanding/analyze_reports.py), so there is only one copy
of the logic.
"""

import json
import logging
import os
import re
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Tuple
from urllib.parse import urlparse

log = logging.getLogger("civicpulse.reports")

ROOT = Path(__file__).resolve().parents[2]  # repo root (holds .env)

CATEGORIES = [
    "road_damage", "streetlight", "garbage", "water_leak",
    "sewerage", "public_facility", "environment", "other",
]
LANG_NAMES = {"en": "English", "ur": "Urdu", "roman_ur": "Roman Urdu", "ps": "Pashto"}
IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
MIME_BY_SUFFIX = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
MAX_IMAGE_BYTES = 10 * 1024 * 1024

# Below this confidence the report is always sent to a human, whatever the model says.
CONFIDENCE_THRESHOLD = 0.6

RETRYABLE_CODES = (429, 500, 502, 503, 504)  # busy or rate limited: wait and try again
FATAL_CODES = (400, 401, 403, 404)           # wrong key, model or request: retrying cannot help

Image = Tuple[bytes, str]  # (file bytes, mime type)


class AnalysisError(Exception):
    """The model could not be used or gave no usable answer."""


class AnalysisConfigError(AnalysisError):
    """LLM_API_KEY or LLM_MODEL is missing."""


class AnalysisSkipped(AnalysisError):
    """There is nothing to analyse (no text and no usable photo)."""


PROMPT = """You analyse public-problem reports sent by citizens in Pakistan to a civic complaints system.
{evidence}

Report text ({language}):
\"\"\"{text}\"\"\"

Decide:
1. category - exactly one of: {categories}
   road_damage = potholes, broken or sunken roads
   streetlight = street lights and electric poles or wires
   garbage = uncollected waste, overflowing bins
   water_leak = burst or leaking water pipes
   sewerage = sewers, manholes, drains, dirty or sewage water
   public_facility = parks, bus stops, public toilets, bridges, public buildings
   environment = air or water pollution, burning waste, tree cutting, mosquito breeding
   other = anything that fits none of the above, or too vague to classify
2. severity - integer 1 to 5
   1 = minor inconvenience, 2 = small problem, 3 = moderate problem affecting many people,
   4 = serious problem, safety or health risk, 5 = critical, immediate danger to life
3. summary - one or two sentences in English describing the problem
4. confidence - number from 0 to 1 for how sure you are of the category
5. needs_human_review - true if you are unsure, if the text and the photo do not agree,
   if the photo looks fake, copied, a screenshot or watermarked, or if the report is too vague;
   otherwise false

Reply with ONLY a JSON object, no other text, in this exact form:
{{"category": "...", "severity": 1, "summary": "...", "confidence": 0.0, "needs_human_review": false}}"""


# ---------------------------------------------------------------- prompt and answer

def build_prompt(report: dict, has_photo: bool, photo_only: bool = False) -> str:
    language = LANG_NAMES.get(report.get("language"), report.get("language") or "unknown")
    text = report.get("text")
    if has_photo and photo_only:
        evidence = "You are given only a photo of the problem. The citizen wrote no text."
        language, text = "not provided", "(none - judge from the photo only)"
    elif has_photo:
        evidence = "You are given a photo of the problem and the text the citizen wrote."
    else:
        evidence = "You are given only the text the citizen wrote (no photo)."
    return PROMPT.format(
        evidence=evidence,
        language=language,
        text=text or "(no text)",
        categories=", ".join(CATEGORIES),
    )


def extract_json(text: Optional[str]) -> dict:
    """Pull the JSON object out of a model reply (it may add code fences)."""
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("no JSON object in model reply")
    return json.loads(text[start:end + 1])


def validate(d: dict) -> dict:
    """Check the model's answer against the contract values. Returns a clean dict."""
    if d.get("category") not in CATEGORIES:
        raise ValueError(f"invalid category: {d.get('category')!r}")
    try:
        severity = int(d["severity"])
    except (KeyError, TypeError, ValueError):
        raise ValueError(f"invalid severity: {d.get('severity')!r}")
    if not 1 <= severity <= 5:
        raise ValueError(f"severity out of range: {severity}")
    summary = d.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        raise ValueError("missing summary")
    try:
        confidence = float(d["confidence"])
    except (KeyError, TypeError, ValueError):
        raise ValueError(f"invalid confidence: {d.get('confidence')!r}")
    confidence = min(1.0, max(0.0, confidence))
    review = d.get("needs_human_review")
    if not isinstance(review, bool):
        raise ValueError(f"invalid needs_human_review: {review!r}")
    return {
        "category": d["category"],
        "severity": severity,
        "summary": summary.strip(),
        "confidence": round(confidence, 2),
        "needs_human_review": review,
    }


def build_result(report_id: str, clean: dict, model: str) -> dict:
    """AIResult exactly as in section 4 of contracts.md."""
    review = clean["needs_human_review"] or clean["confidence"] < CONFIDENCE_THRESHOLD
    return {
        "report_id": report_id,
        "category": clean["category"],
        "severity": clean["severity"],
        "summary": clean["summary"],
        "extracted": None,  # only used for emergency reports
        "confidence": clean["confidence"],
        "needs_human_review": review,
        "model": model,
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


# ---------------------------------------------------------------- the model call

def call_model(client, model: str, prompt: str, image: Optional[Image] = None) -> str:
    """Send one request to Gemini and return the reply text."""
    from google.genai import types

    parts = []
    if image is not None:
        data, mime = image
        parts.append(types.Part.from_bytes(data=data, mime_type=mime))
    parts.append(prompt)
    response = client.models.generate_content(
        model=model,
        contents=parts,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.2,
        ),
    )
    return response.text


def analyze(client, model: str, report: dict, image: Optional[Image] = None,
            attempts: int = 4, photo_only: bool = False) -> dict:
    prompt = build_prompt(report, image is not None, photo_only)
    last_error = None
    for attempt in range(1, attempts + 1):
        try:
            reply = call_model(client, model, prompt, image)
            clean = validate(extract_json(reply))
            return build_result(report["id"], clean, model)
        except Exception as e:  # network, rate limit, bad JSON ...
            last_error = e
            code = getattr(e, "code", None)
            if code in FATAL_CODES:
                break
            if attempt < attempts:
                wait = (15 if code in RETRYABLE_CODES else 5) * attempt
                log.warning("attempt %s failed (%s: %s); retrying in %ss", attempt, type(e).__name__, e, wait)
                time.sleep(wait)
    raise AnalysisError(f"{type(last_error).__name__}: {last_error}")


# ---------------------------------------------------------------- settings and images

def load_env() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv(ROOT / ".env")


def get_model(override: Optional[str] = None) -> str:
    load_env()
    model = (override or os.getenv("LLM_MODEL", "")).strip()
    if not model:
        raise AnalysisConfigError("No model set. Add LLM_MODEL=<name> to .env.")
    return model


_client = None


def get_client():
    global _client
    if _client is None:
        load_env()
        key = os.getenv("LLM_API_KEY", "").strip()
        if not key:
            raise AnalysisConfigError("LLM_API_KEY is empty. Put your Gemini key in .env (LLM_API_KEY=...).")
        from google import genai
        _client = genai.Client(api_key=key)
    return _client


def load_image_file(path: Path) -> Image:
    return path.read_bytes(), MIME_BY_SUFFIX[path.suffix.lower()]


def allowed_image_url(url: str, supabase_url: Optional[str] = None) -> bool:
    """Only download photos that live in our own public 'reports' bucket.

    The API fetches the URLs that clients send, so without this check someone
    could make the server request any address (including internal ones).
    """
    supabase_url = supabase_url if supabase_url is not None else os.getenv("SUPABASE_URL", "")
    if not supabase_url or not url:
        return False
    u, s = urlparse(url), urlparse(supabase_url)
    return (
        u.scheme == "https"
        and bool(s.hostname)
        and u.hostname == s.hostname
        and u.path.startswith("/storage/v1/object/public/reports/")
    )


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch_image(url: str) -> Image:
    request = urllib.request.Request(url, headers={"User-Agent": "civicpulse-api"})
    opener = urllib.request.build_opener(_NoRedirect)
    with opener.open(request, timeout=15) as response:
        mime = (response.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if mime not in IMAGE_TYPES:
            raise ValueError(f"not an allowed image type: {mime!r}")
        data = response.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("image is larger than 10 MB")
    return data, mime


def analyze_report(report: dict) -> dict:
    """The API's entry point: analyse one saved report and return its AIResult."""
    client = get_client()
    model = get_model()

    image = None
    for url in report.get("photo_urls") or []:
        if not allowed_image_url(url):
            log.warning("report %s: photo skipped (not in our reports bucket)", report.get("id"))
            continue
        try:
            image = fetch_image(url)
            break  # only the first usable photo is analysed
        except Exception as e:
            log.warning("report %s: could not download photo (%s)", report.get("id"), e)

    if image is None and not (report.get("text") or "").strip():
        raise AnalysisSkipped("Nothing to analyse: no text and no usable photo.")
    return analyze(client, model, report, image)
