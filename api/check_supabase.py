"""Is the database connection set up correctly?

Run from the api folder:   python check_supabase.py

It reads api/.env, tries the tables the API needs, and tells you what is wrong.
It never prints your key.
"""
import logging
import os

from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(level=logging.INFO, format="  [log] %(message)s")

from shared.errors import ApiError  # noqa: E402
from shared.store import COMPLAINT_CASE_ID, EMERGENCY_CASE_ID, IN_PROGRESS_CASE_ID  # noqa: E402
from shared.supabase_store import SupabaseCaseStore  # noqa: E402


def key_kind(key: str) -> str:
    if key.startswith("sb_secret_"):
        return "secret key (sb_secret_...)  OK"
    if key.startswith("sb_publishable_"):
        return "PUBLISHABLE key  WRONG: use the secret key (sb_secret_...)"
    if key.startswith("eyJ"):
        return "legacy JWT key  OK if it is the service_role key (not anon)"
    return "unknown format  CHECK it"


def main() -> None:
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_SECRET_KEY")
    print("SUPABASE_URL:", url or "MISSING (add it to api/.env)")
    print("SUPABASE_SECRET_KEY:", key_kind(key) if key else "MISSING (add it to api/.env)")
    print("STORE_MODE:", os.getenv("STORE_MODE", "memory"), "(set it to supabase to use the database)")
    if not url or not key:
        return
    if "/" in url.replace("https://", "", 1):
        print("WARNING: SUPABASE_URL should look like https://PROJECT-REF.supabase.co, with nothing after .supabase.co")

    try:
        store = SupabaseCaseStore.from_env()
        store._send("GET", "/cases_api", params={"select": "id", "limit": "1"})
        print("cases_api (view):  reachable  OK")
        store._send("GET", "/case_events", params={"select": "id", "limit": "1"})
        print("case_events table: reachable  OK")
        for name, case_id in [
            ("mock complaint case", COMPLAINT_CASE_ID),
            ("mock emergency case", EMERGENCY_CASE_ID),
            ("mock in-progress case", IN_PROGRESS_CASE_ID),
        ]:
            found = store.get_case(case_id) is not None
            print(f"{name}: {'present' if found else 'missing (run dev_seed_cases.sql if you want it)'}")
    except ApiError as exc:
        print("FAILED:", exc.message)
        print("Look at the [log] line above for the reason (wrong key, wrong URL, missing table ...).")


if __name__ == "__main__":
    main()
