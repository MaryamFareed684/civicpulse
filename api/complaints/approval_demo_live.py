"""Live demo: the workflow pauses for an officer, then changes a REAL case
through the API.

1. Start the API in another terminal (cd api, uvicorn main:app --reload).
   With AUTH_MODE=supabase in api/.env the demo logs in for real.
2. From the api folder run:
       python -m complaints.approval_demo_live
"""
import getpass
import os

import httpx
from dotenv import load_dotenv

load_dotenv()

from complaints.approval_workflow import ApiClient, build_graph, finish_review, start_review  # noqa: E402

DEFAULT_CASE = "9c1e7b44-3333-4d5e-b7a8-2f3e4d5c6b7a"


def supabase_login(email: str, password: str):
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_PUBLISHABLE_KEY")
    if not url or not key:
        print("SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY must be set in api/.env")
        return None
    res = httpx.post(
        f"{url.rstrip('/')}/auth/v1/token",
        params={"grant_type": "password"},
        headers={"apikey": key},
        json={"email": email, "password": password},
        timeout=10.0,
    )
    if res.status_code != 200:
        print("Login failed (wrong email or password?)")
        return None
    return res.json()["access_token"]


def main() -> None:
    base = input("API address [http://127.0.0.1:8000]: ").strip() or "http://127.0.0.1:8000"
    case_id = input(f"Case id [{DEFAULT_CASE}]: ").strip() or DEFAULT_CASE
    category = input("Category [road_damage]: ").strip() or "road_damage"
    email = input("Officer email [officer@civicpulse-test.com]: ").strip() or "officer@civicpulse-test.com"
    token = supabase_login(email, getpass.getpass("Password (hidden): "))
    if not token:
        return
    credentials = {"token": token}

    graph = build_graph(ApiClient(httpx.Client(base_url=base, timeout=15.0)))
    thread_id = f"live-{case_id}"

    review = start_review(graph, thread_id, case_id, category, "Case from the live demo", credentials)
    print("\nThe AI suggests:", review["suggested_department"])
    print("Reason:", review["reason"])
    print("\nThe workflow is PAUSED. Nothing has changed in the database yet.")

    choice = ""
    while choice not in ("a", "r"):
        choice = input("Officer decision: approve (a) or reject (r)? ").strip().lower()
    note = None
    if choice == "r":
        note = input("Reason for rejecting (required): ").strip()

    result = finish_review(graph, thread_id, "approve" if choice == "a" else "reject", note, credentials)
    if result.get("error"):
        print("\nThe API refused the change ->", result["error"])
    else:
        print(f"\nThe API changed the case. Its status is now: {result['final_status']}")


if __name__ == "__main__":
    main()
