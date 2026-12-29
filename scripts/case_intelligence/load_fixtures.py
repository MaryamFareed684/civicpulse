"""Load fixture reports into Supabase and save their embeddings.

Run from the repo root:
    python scripts/case_intelligence/load_fixtures.py
    python scripts/case_intelligence/load_fixtures.py --fixtures fixtures/complaints/m1_complaints.json
Needs SUPABASE_URL, SUPABASE_SECRET_KEY and LLM_API_KEY in .env.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "api"))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from cases.embeddings import embed_texts  # noqa: E402
from cases.loader import load_items  # noqa: E402
from cases.rest import Rest  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fixtures", default=str(ROOT / "fixtures" / "complaints" / "m2_duplicates.json"))
    args = ap.parse_args()

    items = json.loads(Path(args.fixtures).read_text(encoding="utf-8"))
    print(f"Loaded {len(items)} fixture reports from {args.fixtures}")
    summary = load_items(Rest.from_env(), items, embed_texts)
    print("Done:", summary)


if __name__ == "__main__":
    main()
