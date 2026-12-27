"""Log in as a test user and copy the access token to the clipboard.

Run from the api folder:
    python login_token.py officer@civicpulse-test.com

It asks for the password (hidden), logs in with Supabase, shows the user's id
and role, and puts the token on your clipboard WITHOUT printing it. In Swagger
(/docs) click "Authorize" and paste it. Tokens expire after about an hour; run
this again for a fresh one.
"""
import getpass
import os
import subprocess
import sys

import httpx
from dotenv import load_dotenv

load_dotenv()

from shared.auth import SupabaseAuth  # noqa: E402
from shared.errors import ApiError  # noqa: E402


def main() -> None:
    url = os.getenv("SUPABASE_URL")
    publishable = os.getenv("SUPABASE_PUBLISHABLE_KEY")
    if not url or not publishable:
        print("SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY must be set in api/.env")
        return
    if not publishable.startswith("sb_publishable_"):
        print("WARNING: SUPABASE_PUBLISHABLE_KEY should start with sb_publishable_")

    email = sys.argv[1] if len(sys.argv) > 1 else input("Email: ").strip()
    password = getpass.getpass("Password (hidden): ")

    try:
        res = httpx.post(
            f"{url.rstrip('/')}/auth/v1/token",
            params={"grant_type": "password"},
            headers={"apikey": publishable},
            json={"email": email, "password": password},
            timeout=10.0,
        )
    except httpx.HTTPError as exc:
        print("Could not reach Supabase:", exc)
        return

    if res.status_code != 200:
        text = res.text
        if "Invalid API key" in text:
            print("FAILED: Supabase does not accept SUPABASE_PUBLISHABLE_KEY.")
            print("Copy it again from Settings -> API Keys (use the copy button, do not retype it),")
            print("and make sure you are in the CivicPulse project.")
        elif "Invalid login credentials" in text:
            print("FAILED: wrong email or password.")
        elif "not confirmed" in text:
            print("FAILED: this user is not confirmed (create it with Auto Confirm on).")
        else:
            print(f"FAILED ({res.status_code}):", text[:300])
        return

    token = res.json()["access_token"]
    try:
        user = SupabaseAuth.from_env().user_from_token(token)
        print(f"Logged in.  user id: {user.id}   role: {user.role}")
    except ApiError as exc:
        print("The login worked, but the role lookup failed:", exc.message)
        print("(Did you run profiles.sql in Supabase?)")

    if sys.platform.startswith("win"):
        subprocess.run(["clip"], input=token.encode(), check=False)
        print("Token copied to the clipboard (not shown). In Swagger click Authorize and paste it.")
    else:
        print(f"Token received ({len(token)} characters). Copy it from your own tooling.")


if __name__ == "__main__":
    main()
