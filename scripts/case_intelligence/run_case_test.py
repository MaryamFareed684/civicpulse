"""Run the case-creation logic on the fixture reports and measure it (Week 2, task 5).

Run from the repo root (after load_fixtures.py):
    python scripts/case_intelligence/run_case_test.py
It first removes any cases that these fixture reports are already in, so every run starts
clean, then builds cases from scratch, counts the planted duplicate groups that were merged
correctly / split / wrongly merged, and writes the result to docs/case-merge-test.md.
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "api"))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from cases import intelligence  # noqa: E402
from cases.db import SupabaseCaseDB  # noqa: E402
from cases.evaluation import evaluate  # noqa: E402
from cases.rest import Rest  # noqa: E402


def run(rest, items, threshold, radius_m, window_days, out_path):
    ids = [it["report"]["id"] for it in items]
    group_of = {it["report"]["id"]: it["expected"]["duplicate_group"] for it in items}
    id_list = "in.(" + ",".join(ids) + ")"

    # 1. start clean: delete the cases these reports are in (their links go with them)
    old = {r["case_id"] for r in rest.select("case_reports", select="case_id", report_id=id_list)}
    if old:
        rest.delete("cases", {"id": "in.(" + ",".join(old) + ")"})

    # 2. build the cases, oldest report first
    db = SupabaseCaseDB(rest)
    actions = intelligence.process_pending(db, ids, threshold=threshold, radius_m=radius_m, window_days=window_days)

    # 3. measure
    case_of = {rid: None for rid in ids}
    for row in rest.select("case_reports", select="report_id,case_id", report_id=id_list):
        case_of[row["report_id"]] = row["case_id"]
    result = evaluate(group_of, case_of)
    write_report(result, actions, threshold, radius_m, window_days, out_path, len(items))
    return result


def write_report(r, actions, threshold, radius_m, window_days, out_path, n_reports):
    p = r["pairs"]
    created = sum(a["action"] == "created" for a in actions)
    joined = sum(a["action"] == "joined" for a in actions)
    lines = [
        "# Case merge test (Member 2, Week 2)",
        "",
        f"Run on {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} with the {n_reports} fake reports in "
        "`fixtures/complaints/m2_duplicates.json` (10 planted duplicate groups, 5 decoys, 5 single reports).",
        "",
        "## Settings",
        "",
        f"- Text similarity at least {threshold}",
        f"- Distance at most {radius_m:g} m",
        f"- Sent within {window_days} days of each other",
        "",
        "## Result",
        "",
        "| Measure | Number |",
        "|---|---|",
        f"| Planted groups | {r['groups']} |",
        f"| Merged correctly (all reports in one case, no outsiders) | {len(r['correct'])} |",
        f"| Split (reports of one group ended up in different cases) | {len(r['split'])} |",
        f"| Group merged together with outsiders | {len(r['group_with_outsiders'])} |",
        f"| Wrong merges (cases that mix reports that should be apart) | {len(r['wrong_merges'])} |",
        f"| Cases created / reports joined to an existing case | {created} / {joined} |",
        f"| Report pairs: correct / wrongly joined / missed | {p['tp']} / {p['fp']} / {p['fn']} |",
        f"| Pair precision / recall | {p['precision']:.2f} / {p['recall']:.2f} |",
        "",
    ]
    if r["split"]:
        lines += ["Split groups: " + ", ".join(r["split"]), ""]
    if r["group_with_outsiders"]:
        lines += ["Groups merged with outsiders: " + ", ".join(r["group_with_outsiders"]), ""]
    for w in r["wrong_merges"]:
        lines.append(f"- Wrong merge: a case of {w['reports']} reports mixes {', '.join(w['groups']) or 'ungrouped reports'}"
                     + (" and ungrouped reports" if w["has_ungrouped"] and w["groups"] else ""))
    lines += [
        "",
        "## Notes",
        "",
        "- The reports are fake and were written by us, so this shows the logic works, not how it will do on real citizen reports.",
        "- A report that matches two different open cases joins the closer one; the two cases are not merged with each other yet.",
    ]
    Path(out_path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fixtures", default=str(ROOT / "fixtures" / "complaints" / "m2_duplicates.json"))
    ap.add_argument("--threshold", type=float, default=intelligence.THRESHOLD)
    ap.add_argument("--radius-m", type=float, default=intelligence.RADIUS_M)
    ap.add_argument("--window-days", type=int, default=intelligence.WINDOW_DAYS)
    ap.add_argument("--out", default=str(ROOT / "docs" / "case-merge-test.md"))
    args = ap.parse_args()

    items = json.loads(Path(args.fixtures).read_text(encoding="utf-8"))
    r = run(Rest.from_env(), items, args.threshold, args.radius_m, args.window_days, args.out)
    p = r["pairs"]
    print(f"Planted groups: {r['groups']} | merged correctly: {len(r['correct'])} | split: {len(r['split'])} | "
          f"with outsiders: {len(r['group_with_outsiders'])} | wrong merges: {len(r['wrong_merges'])}")
    print(f"Pair precision {p['precision']:.2f}, recall {p['recall']:.2f}")
    print(f"Written to {args.out}")


if __name__ == "__main__":
    main()
