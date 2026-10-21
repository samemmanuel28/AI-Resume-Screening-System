"""
Cleaning worker: fetches raw uploads from the backend, cleans them with the
preprocessing pipeline, and sends the cleaned results back.
(Abhishek's script, set up for Sannidhi's data folder.)

Run from the data folder:
    python clean_pending_uploads.py              # clean everything pending once
    python clean_pending_uploads.py --watch 30   # keep checking every 30 seconds (Ctrl+C to stop)

Login: set these once per terminal (PowerShell) so the password is never saved in the file:
    $env:API_EMAIL = "your@email.com"
    $env:API_PASSWORD = "yourpassword"
If they aren't set, the script asks for them.

Backend: the live Render one by default. For Abhishek's local server:
    $env:API_BASE_URL = "http://127.0.0.1:8000"
"""
import getpass
import os
import sys
import time

import requests

# ---- 1. Sannidhi's parsing functions (same folder) ----------------------------
from parse_jd import parse_jd_text
from parse_resume import parse_resume_text

# ---- 2. Backend settings -----------------------------------------------------
BASE_URL = os.environ.get("API_BASE_URL", "https://ai-resume-screening-system-f30v.onrender.com").rstrip("/")
BATCH_SIZE = 50

PARSERS = {
    "resume": parse_resume_text,
    "job": parse_jd_text,
}


def login() -> dict:
    email = os.environ.get("API_EMAIL") or input("Backend login email: ").strip()
    password = os.environ.get("API_PASSWORD") or getpass.getpass("Password (hidden): ")
    r = requests.post(f"{BASE_URL}/auth/login", params={"email": email, "password": password}, timeout=120)
    if r.status_code == 401:
        sys.exit("Login failed: wrong email or password (create an account at /docs -> POST /auth/signup).")
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def process(upload_type: str, headers: dict) -> None:
    parse = PARSERS[upload_type]
    done = set()
    counts = {"processed": 0, "failed": 0, "rejected": 0}

    while True:
        # Rejected (422) uploads stay pending at the front of the queue, so skip past them
        r = requests.get(f"{BASE_URL}/uploads",
                         params={"upload_type": upload_type, "limit": BATCH_SIZE, "skip": counts["rejected"]},
                         headers=headers, timeout=120)
        r.raise_for_status()
        batch = [u for u in r.json() if u["upload_id"] not in done]
        if not batch:
            break

        for upload in batch:
            done.add(upload["upload_id"])
            try:
                cleaned = parse(upload["raw_text"])
            except Exception as e:
                # A crash in the parser becomes a failed upload instead of stopping the whole run
                cleaned = {"error": f"Parser crashed: {e}"}

            resp = requests.post(f"{BASE_URL}/uploads/{upload['upload_id']}/result",
                                 json=cleaned, headers=headers, timeout=120)
            if resp.status_code == 200:
                counts[resp.json()["status"]] += 1
            else:
                # 422 = cleaned data didn't match the agreed format; the upload stays pending
                counts["rejected"] += 1
                print(f"  {upload['upload_id']}: {resp.status_code} {resp.text[:300]}")

    print(f"{upload_type}: {counts}")


if __name__ == "__main__":
    print(f"Backend: {BASE_URL} (can take up to a minute to wake up on Render's free plan)")
    headers = login()
    watch = int(sys.argv[sys.argv.index("--watch") + 1]) if "--watch" in sys.argv else 0
    while True:
        process("job", headers)       # jobs first, so resumes that applied to a job find it
        process("resume", headers)
        if not watch:
            break
        try:
            time.sleep(watch)
        except KeyboardInterrupt:
            print("\nStopped.")
            break
