"""CivicPulse - Member 1: report understanding script.

Sends each sample photo (and the text of its report) to a Gemini vision-language
model and prints the result as a JSON array of AIResult objects, following
section 4 of docs/contracts/contracts.md.

Photos are matched to reports by file name: m1_21_pothole_school.jpg belongs to
report number 21 (the 21st item) in fixtures/complaints/m1_complaints.json.

Setup (from the repo root):
    python -m pip install -r scripts/reports_understanding/requirements.txt
    # put your key in .env:  LLM_API_KEY=...   and   LLM_MODEL=...

Examples:
    python scripts/reports_understanding/analyze_reports.py --list-models
    python scripts/reports_understanding/analyze_reports.py
    python scripts/reports_understanding/analyze_reports.py --report 21 --report 30
    python scripts/reports_understanding/analyze_reports.py --photo-only
    python scripts/reports_understanding/analyze_reports.py --text-only --limit 5
    python scripts/reports_understanding/analyze_reports.py --out results.json

The JSON goes to stdout. Progress messages go to stderr, so the output stays
valid JSON.
"""

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FIXTURES = ROOT / "fixtures" / "complaints" / "m1_complaints.json"
DEFAULT_PHOTOS = ROOT / "fixtures" / "complaints" / "photos"

CATEGORIES = [
    "road_damage", "streetlight", "garbage", "water_leak",
    "sewerage", "public_facility", "environment", "other",
]
PHOTO_RE = re.compile(r"^m1_(\d{2})_.*\.(jpe?g|png|webp)$", re.IGNORECASE)
MIME = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
LANG_NAMES = {"en": "English", "ur": "Urdu", "roman_ur": "Roman Urdu", "ps": "Pashto"}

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


def log(msg=""):
    print(msg, file=sys.stderr, flush=True)


def build_prompt(report, has_photo, photo_only=False):
    if has_photo and photo_only:
        evidence = "You are given only a photo of the problem. The citizen wrote no text."
        language, text = "not provided", "(none - judge from the photo only)"
    elif has_photo:
        evidence = "You are given a photo of the problem and the text the citizen wrote."
        language, text = LANG_NAMES.get(report["language"], report["language"]), report["text"]
    else:
        evidence = "You are given only the text the citizen wrote (no photo)."
        language, text = LANG_NAMES.get(report["language"], report["language"]), report["text"]
    return PROMPT.format(
        evidence=evidence,
        language=language,
        text=text or "(no text)",
        categories=", ".join(CATEGORIES),
    )


def extract_json(text):
    """Pull the JSON object out of a model reply (it may add code fences)."""
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("no JSON object in model reply")
    return json.loads(text[start:end + 1])


def validate(d):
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


def build_result(report_id, clean, model):
    """AIResult exactly as in section 4 of contracts.md."""
    return {
        "report_id": report_id,
        "category": clean["category"],
        "severity": clean["severity"],
        "summary": clean["summary"],
        "extracted": None,  # only used for emergency reports
        "confidence": clean["confidence"],
        "needs_human_review": clean["needs_human_review"],
        "model": model,
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def call_model(client, model, prompt, image_path=None):
    """Send one request to Gemini and return the reply text."""
    from google.genai import types

    parts = []
    if image_path is not None:
        mime = MIME[image_path.suffix.lower()]
        parts.append(types.Part.from_bytes(data=image_path.read_bytes(), mime_type=mime))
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


def analyze(client, model, report, image_path=None, attempts=4, photo_only=False):
    prompt = build_prompt(report, image_path is not None, photo_only)
    last_error = None
    for attempt in range(1, attempts + 1):
        try:
            reply = call_model(client, model, prompt, image_path)
            clean = validate(extract_json(reply))
            return build_result(report["id"], clean, model)
        except Exception as e:  # network, rate limit, bad JSON ...
            last_error = e
            # Wrong model name, bad key, bad request: retrying cannot fix these.
            if getattr(e, "code", None) in (400, 401, 403, 404):
                break
            if attempt < attempts:
                # Busy or rate-limited servers need a longer pause than other errors.
                busy = getattr(e, "code", None) in (429, 500, 502, 503, 504)
                wait = (15 if busy else 5) * attempt
                log(f"    attempt {attempt} failed ({type(e).__name__}: {e}); retrying in {wait}s")
                time.sleep(wait)
    raise RuntimeError(f"{type(last_error).__name__}: {last_error}")


def list_models(client):
    names = []
    for m in client.models.list():
        actions = getattr(m, "supported_actions", None) or []
        if actions and "generateContent" not in actions:
            continue
        names.append(m.name.replace("models/", "", 1))
    for n in sorted(names):
        print(n)
    log("\nPut one of these names in .env as LLM_MODEL=<name>. Pick a Flash model first;"
        " some models may not be allowed on the free tier.")


def get_client():
    from dotenv import load_dotenv
    from google import genai

    load_dotenv(ROOT / ".env")
    key = os.getenv("LLM_API_KEY", "").strip()
    if not key:
        sys.exit("LLM_API_KEY is empty. Put your Gemini key in .env (LLM_API_KEY=...).")
    return genai.Client(api_key=key)


def collect_items(args, fixtures):
    """Return a list of (report_no, report, expected, photo_path_or_None)."""
    wanted = set(args.report) if args.report else None
    items = []
    if args.text_only:
        for no, item in enumerate(fixtures, start=1):
            if wanted is None or no in wanted:
                items.append((no, item["report"], item.get("expected", {}), None))
    else:
        if not args.photos.is_dir():
            sys.exit(f"Photos folder not found: {args.photos}")
        for path in sorted(args.photos.iterdir()):
            m = PHOTO_RE.match(path.name)
            if not m:
                continue
            no = int(m.group(1))
            if no < 1 or no > len(fixtures):
                log(f"skipping {path.name}: no report number {no}")
                continue
            if wanted is None or no in wanted:
                item = fixtures[no - 1]
                items.append((no, item["report"], item.get("expected", {}), path))
        if not items:
            sys.exit(f"No photos named m1_NN_*.jpg found in {args.photos}")
    return items[: args.limit] if args.limit else items


def main():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass

    p = argparse.ArgumentParser(description="Classify citizen reports with a vision-language model.")
    p.add_argument("--list-models", action="store_true", help="show models your key can use, then exit")
    p.add_argument("--model", help="model name (default: LLM_MODEL from .env)")
    p.add_argument("--report", type=int, action="append", help="only this report number (repeatable)")
    p.add_argument("--text-only", action="store_true", help="analyse report text only, no photos")
    p.add_argument("--photo-only", action="store_true",
                   help="hide the report text and judge from the photo alone (harder test)")
    p.add_argument("--limit", type=int, help="stop after N items")
    p.add_argument("--delay", type=float, default=6.0, help="seconds between requests (free tier is rate limited)")
    p.add_argument("--out", type=Path, help="also save the JSON to this file")
    p.add_argument("--fixtures", type=Path, default=DEFAULT_FIXTURES)
    p.add_argument("--photos", type=Path, default=DEFAULT_PHOTOS)
    args = p.parse_args()

    client = get_client()
    if args.list_models:
        list_models(client)
        return

    model = (args.model or os.getenv("LLM_MODEL", "")).strip()
    if not model:
        sys.exit("No model set. Run with --list-models, then add LLM_MODEL=<name> to .env.")

    if args.photo_only and args.text_only:
        sys.exit("Use either --photo-only or --text-only, not both.")
    fixtures = json.loads(args.fixtures.read_text(encoding="utf-8"))
    items = collect_items(args, fixtures)

    results, failures = [], 0
    cat_ok = sev_close = compared = 0
    for i, (no, report, expected, photo) in enumerate(items, start=1):
        label = photo.name if photo else "(text only)"
        log(f"[{i}/{len(items)}] report {no:02d} {label}")
        try:
            result = analyze(client, model, report, photo, photo_only=args.photo_only)
        except Exception as e:
            failures += 1
            log(f"    FAILED: {e}")
        else:
            results.append(result)
            if expected:
                compared += 1
                same_cat = result["category"] == expected.get("category")
                close = abs(result["severity"] - expected.get("severity", 0)) <= 1
                cat_ok += same_cat
                sev_close += close
                log(f"    expected {expected.get('category')}/{expected.get('severity')}"
                    f"  got {result['category']}/{result['severity']}"
                    f"  conf {result['confidence']}  review {result['needs_human_review']}"
                    f"  [{'category OK' if same_cat else 'CATEGORY DIFFERS'}]")
        if i < len(items):
            time.sleep(args.delay)

    output = json.dumps(results, ensure_ascii=False, indent=2)
    print(output)
    if args.out:
        args.out.write_text(output + "\n", encoding="utf-8")
        log(f"\nSaved to {args.out}")
    if compared:
        log(f"\nCategory matches: {cat_ok}/{compared}   Severity within 1: {sev_close}/{compared}")
    if failures:
        log(f"{failures} item(s) failed.")
        sys.exit(1)


if __name__ == "__main__":
    main()