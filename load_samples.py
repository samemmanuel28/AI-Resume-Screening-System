import json
import requests

BASE_URL = "http://127.0.0.1:8000"   # change to the Render URL to load into the deployed app
EMAIL = "abhishek@test.com"             # your account
PASSWORD = "test1234"

JOBS_FILE = "ml/matching/sample_jobs.json"
RESUMES_FILE = "ml/matching/sample_resumes.json"


def main():
    # 1. Log in and get a token
    r = requests.post(f"{BASE_URL}/auth/login", params={"email": EMAIL, "password": PASSWORD})
    r.raise_for_status()
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

    # 2. Load the files
    with open(JOBS_FILE, encoding="utf-8") as f:
        jobs = json.load(f)
    with open(RESUMES_FILE, encoding="utf-8") as f:
        candidates = json.load(f)

    # 3. Insert jobs
    r = requests.post(f"{BASE_URL}/jobs/bulk", json=jobs, headers=headers)
    print("Jobs:", r.status_code, r.json())

    # 4. Insert candidates
    r = requests.post(f"{BASE_URL}/candidates/bulk", json=candidates, headers=headers)
    print("Candidates:", r.status_code, r.json())


if __name__ == "__main__":
    main()