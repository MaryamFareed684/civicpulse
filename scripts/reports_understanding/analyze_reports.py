"""CivicPulse - Member 1: report understanding script.

Sends each sample photo (and the text of its report) to a Gemini vision-language
model and prints the result as a JSON array of AIResult objects, following
section 4 of docs/contracts/contracts.md.

The AI logic lives in api/reports/analysis.py, so the script and the API use
exactly the same code.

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
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "api"))

from reports.analysis import (  # noqa: E402
    AnalysisConfigError,
    analyze,
    get_client,
    get_model,
    load_image_file,
)

DEFAULT_FIXTURES = ROOT / "fixtures" / "complaints" / "m1_complaints.json"
DEFAULT_PHOTOS = ROOT / "fixtures" / "complaints" / "photos"
PHOTO_RE = re.compile(r"^m1_(\d{2})_.*\.(jpe?g|png|webp)$", re.IGNORECASE)


def log(msg=""):
    print(msg, file=sys.stderr, flush=True)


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

    if args.photo_only and args.text_only:
        sys.exit("Use either --photo-only or --text-only, not both.")

    try:
        client = get_client()
        if args.list_models:
            list_models(client)
            return
        model = get_model(args.model)
    except AnalysisConfigError as e:
        sys.exit(str(e))

    fixtures = json.loads(args.fixtures.read_text(encoding="utf-8"))
    items = collect_items(args, fixtures)

    results, failures = [], 0
    cat_ok = sev_close = compared = 0
    for i, (no, report, expected, photo) in enumerate(items, start=1):
        label = photo.name if photo else "(text only)"
        log(f"[{i}/{len(items)}] report {no:02d} {label}")
        try:
            image = load_image_file(photo) if photo else None
            result = analyze(client, model, report, image, photo_only=args.photo_only)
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
