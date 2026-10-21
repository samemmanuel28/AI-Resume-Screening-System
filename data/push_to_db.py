
Push to db · PY
"""
push_to_db.py — One-time bulk load of the processed datasets into the database,
through Abhishek's API (POST /candidates/bulk and /jobs/bulk, login required).
 
    python push_to_db.py                          # DRY RUN: checks everything, sends nothing
    python push_to_db.py --send --limit 10        # send only 10 of each first (safe test)
    python push_to_db.py --send                   # send everything
    python push_to_db.py --send --only resumes    # just resumes (or: --only jobs)
 
Login (same as clean_pending_uploads.py), set once per terminal:
    $env:API_EMAIL = "your@email.com"
    $env:API_PASSWORD = "yourpassword"
Backend: Render by default; for a local server set $env:API_BASE_URL = "http://127.0.0.1:8000"
 
Safe to re-run: the backend skips records that already exist ("already exists").
"""
 
import argparse
import getpass
import json
import os
import sys
import time
 
from schema import check_record
 
DEFAULT_URL = os.environ.get("API_BASE_URL", "https://ai-resume-screening-system-f30v.onrender.com")
 
TARGETS = {
    #  name       file                   endpoint              schema kind
    "resumes": ("resumes_clean.json", "/candidates/bulk", "resume"),
    "jobs":    ("jobs_final.json",    "/jobs/bulk",       "job"),
}
 
BATCH_SIZE = 100            # records per request
TIMEOUT = 120               # seconds per request (Render cold start can take ~1 min)
RETRIES = 4                 # attempts per batch for timeouts / 502 / 503 / 504
RETRY_STATUS = {429, 502, 503, 504}
 
 
def load_records(path, kind, limit):
    with open(path, encoding="utf-8") as f:
        records = json.load(f)
    if limit:
        records = records[:limit]
    good, bad = [], 0
    for record in records:
        if check_record(record, kind):
            bad += 1
        else:
            good.append(record)
    return good, bad
 
 
def login(session, base_url):
    email = os.environ.get("API_EMAIL") or input("Backend login email: ").strip()
    password = os.environ.get("API_PASSWORD") or getpass.getpass("Password (hidden): ")
    print(f"Logging in to {base_url} (can take up to a minute on Render's free plan)...")
    r = session.post(f"{base_url}/auth/login", params={"email": email, "password": password}, timeout=TIMEOUT)
    if r.status_code == 401:
        sys.exit("Login failed: wrong email or password (create an account at /docs -> POST /auth/signup).")
    r.raise_for_status()
    session.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    print("Logged in.")
 
 
def post_with_retry(session, url, payload):
    """Return (ok, status, body_text). Retries only on temporary problems."""
    import requests
    wait = 5
    for attempt in range(1, RETRIES + 1):
        try:
            response = session.post(url, json=payload, timeout=TIMEOUT)
            if response.status_code in RETRY_STATUS and attempt < RETRIES:
                print(f"    server busy ({response.status_code}), retrying in {wait}s...")
            else:
                return response.ok, response.status_code, response.text
        except (requests.ConnectionError, requests.Timeout) as e:
            if attempt == RETRIES:
                return False, None, f"{type(e).__name__}: {e}"
            print(f"    no response yet ({type(e).__name__}), retrying in {wait}s...")
        time.sleep(wait)
        wait *= 2
    return False, None, "gave up after retries"
 
 
def push(name, args, session):
    path, endpoint, kind = TARGETS[name]
    if not os.path.exists(path):
        print(f"\n[{name}] {path} not found - run run_pipeline.py first. Skipping.")
        return True
 
    records, bad = load_records(path, kind, args.limit)
    url = args.url.rstrip("/") + endpoint
    n_batches = (len(records) + args.batch_size - 1) // args.batch_size
    print(f"\n[{name}] {len(records)} valid records from {path}"
          + (f" ({bad} failed the schema check and will NOT be sent)" if bad else "")
          + f" -> {n_batches} batch(es) of up to {args.batch_size} -> POST {url}")
 
    if not args.send:
        preview = f"push_preview_{name}.json"
        with open(preview, "w", encoding="utf-8") as f:
            json.dump(records[:2], f, indent=2, ensure_ascii=False, allow_nan=False)
        print(f"[{name}] DRY RUN - nothing sent. Example payload saved to {preview}")
        return True
 
    created = skipped = 0
    for start in range(0, len(records), args.batch_size):
        batch = records[start:start + args.batch_size]
        number = start // args.batch_size + 1
        ok, status, body = post_with_retry(session, url, batch)
        if ok:
            try:
                summary = json.loads(body)
                created += summary.get("created_count", 0)
                skipped += summary.get("skipped_count", 0)
            except ValueError:
                pass
            print(f"  batch {number}/{n_batches}: OK - {created} created, {skipped} skipped so far")
            continue
        print(f"\n  batch {number}/{n_batches} FAILED (status {status})")
        print("  Server said:", (body or "")[:1500])
        if status in (401, 403):
            print("  -> Not logged in / token expired. Run the script again.")
        elif status == 404:
            print("  -> The endpoint doesn't exist on this server. Ask Abhishek if it's deployed.")
        elif status == 422:
            print("  -> The API rejected the format. Send Abhishek this message.")
        print(f"[{name}] Stopped. {created} created, {skipped} skipped before the error.")
        return False
 
    print(f"[{name}] Done: {created} created, {skipped} skipped (already in the database).")
    return True
 
 
def main():
    parser = argparse.ArgumentParser(description="Send processed resumes/jobs to the backend API.")
    parser.add_argument("--send", action="store_true", help="actually send (default is a dry run)")
    parser.add_argument("--only", choices=list(TARGETS), help="send only resumes or only jobs")
    parser.add_argument("--limit", type=int, default=0, help="send only the first N records of each")
    parser.add_argument("--batch-size", type=int, default=BATCH_SIZE)
    parser.add_argument("--url", default=DEFAULT_URL, help="API base URL (default: Render deployment)")
    args = parser.parse_args()
 
    print("MODE:", "SENDING" if args.send else "DRY RUN (add --send to really upload)")
    session = None
    if args.send:
        import requests
        session = requests.Session()
        login(session, args.url.rstrip("/"))
 
    names = [args.only] if args.only else list(TARGETS)
    all_ok = all(push(name, args, session) for name in names)
    sys.exit(0 if all_ok else 1)
 
 
if __name__ == "__main__":
    main()
 
