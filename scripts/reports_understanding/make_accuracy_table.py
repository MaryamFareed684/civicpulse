"""CivicPulse - Member 1: build the accuracy table for the 35 fake complaints.

Reads the fixtures (the correct answers) and a results file made by
analyze_reports.py, then writes a short Markdown report.

Example (from the repo root):
    python scripts/reports_understanding/analyze_reports.py --text-only --out D:/results_text.json
    python scripts/reports_understanding/make_accuracy_table.py --results D:/results_text.json
"""

import argparse
import json
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LANG_NAMES = {"en": "English", "ur": "Urdu", "roman_ur": "Roman Urdu", "ps": "Pashto"}


def pct(a, b):
    return f"{a}/{b} ({round(100 * a / b)}%)" if b else "-"


def summarise(rows):
    n = len(rows)
    cat = sum(r["cat_ok"] for r in rows)
    exact = sum(r["sev_diff"] == 0 for r in rows)
    close = sum(r["sev_diff"] <= 1 for r in rows)
    return n, cat, exact, close


def table(title_col, groups):
    lines = [f"| {title_col} | Reports | Category correct | Severity exact | Severity within 1 |",
             "|---|---|---|---|---|"]
    for name, rows in groups:
        n, cat, exact, close = summarise(rows)
        lines.append(f"| {name} | {n} | {pct(cat, n)} | {pct(exact, n)} | {pct(close, n)} |")
    return "\n".join(lines)


def main():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    p = argparse.ArgumentParser()
    p.add_argument("--results", type=Path, required=True, help="JSON file written by analyze_reports.py --out")
    p.add_argument("--fixtures", type=Path, default=ROOT / "fixtures" / "complaints" / "m1_complaints.json")
    p.add_argument("--out", type=Path, default=ROOT / "docs" / "accuracy-m1.md")
    args = p.parse_args()

    fixtures = json.loads(args.fixtures.read_text(encoding="utf-8"))
    results = {r["report_id"]: r for r in json.loads(args.results.read_text(encoding="utf-8"))}

    rows, missing = [], []
    for no, item in enumerate(fixtures, start=1):
        rep, exp = item["report"], item["expected"]
        res = results.get(rep["id"])
        if res is None:
            missing.append(no)
            continue
        rows.append({
            "no": no,
            "language": rep["language"],
            "exp_cat": exp["category"], "got_cat": res["category"],
            "exp_sev": exp["severity"], "got_sev": res["severity"],
            "cat_ok": res["category"] == exp["category"],
            "sev_diff": abs(res["severity"] - exp["severity"]),
            "conf": res["confidence"],
            "review": res["needs_human_review"],
            "model": res["model"],
        })
    if not rows:
        sys.exit("No results matched the fixtures. Check the --results file.")

    by_cat, by_lang = defaultdict(list), defaultdict(list)
    for r in rows:
        by_cat[r["exp_cat"]].append(r)
        by_lang[r["language"]].append(r)

    n, cat, exact, close = summarise(rows)
    mean_err = sum(r["sev_diff"] for r in rows) / n
    wrong = [r for r in rows if not r["cat_ok"]]
    off2 = [r for r in rows if r["sev_diff"] >= 2]
    flagged = [r for r in rows if r["review"]]
    models = sorted({r["model"] for r in rows})

    out = []
    out.append("# Accuracy of the report classifier on the 35 fake complaints\n")
    out.append(f"Date: {date.today().isoformat()}  ")
    out.append(f"Model: {', '.join(models)}  ")
    out.append("Input: report text only (no photos)  ")
    out.append("Source of correct answers: `fixtures/complaints/m1_complaints.json` (`expected` block)\n")
    out.append("## Overall\n")
    out.append(f"- Reports analysed: {n} of {len(fixtures)}" + (f" (not analysed: {missing})" if missing else ""))
    out.append(f"- Category correct: **{pct(cat, n)}**")
    out.append(f"- Severity exactly equal: **{pct(exact, n)}**")
    out.append(f"- Severity within 1 point: **{pct(close, n)}**")
    out.append(f"- Average severity error: {mean_err:.2f} points")
    out.append(f"- Flagged `needs_human_review`: {len(flagged)} of {n}\n")
    out.append("## By language\n")
    out.append(table("Language", [(LANG_NAMES.get(k, k), by_lang[k]) for k in ["en", "roman_ur", "ur", "ps"] if k in by_lang]))
    out.append("\n## By category (expected category)\n")
    out.append(table("Category", sorted(by_cat.items())))
    out.append("\n## Wrong categories\n")
    if wrong:
        out.append("| Report no. | Language | Expected | Got | Confidence | Flagged for review |")
        out.append("|---|---|---|---|---|---|")
        for r in wrong:
            out.append(f"| {r['no']} | {LANG_NAMES.get(r['language'], r['language'])} | {r['exp_cat']} | {r['got_cat']} | {r['conf']} | {'yes' if r['review'] else 'no'} |")
    else:
        out.append("None.")
    out.append("\n## Severity off by 2 or more\n")
    if off2:
        out.append("| Report no. | Language | Category | Expected | Got |")
        out.append("|---|---|---|---|---|")
        for r in off2:
            out.append(f"| {r['no']} | {LANG_NAMES.get(r['language'], r['language'])} | {r['exp_cat']} | {r['exp_sev']} | {r['got_sev']} |")
    else:
        out.append("None.")
    out.append("\n## Notes and limits\n")
    out.append("- The fake reports were written by the team, so the texts are clearer than real citizen reports. Real accuracy is likely lower.")
    out.append("- Severity is partly a judgement call. \"Within 1 point\" is the fairer measure.")
    out.append("- The Pashto texts have not been checked by a native speaker.")
    out.append("- Only 35 reports, so small differences between languages or categories are not reliable.")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"Saved {args.out}")
    print(f"Category correct: {pct(cat, n)}   Severity exact: {pct(exact, n)}   within 1: {pct(close, n)}")
    for r in wrong:
        text = fixtures[r["no"] - 1]["report"]["text"]
        print(f"  WRONG report {r['no']} ({r['language']}): expected {r['exp_cat']}, got {r['got_cat']}  | {text[:70]}")


if __name__ == "__main__":
    main()
