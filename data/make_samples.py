"""
make_samples.py — Small test files for Sam to build the matching code on.

    sample_resumes.json : 10 complete resumes from resumes_clean.json
    sample_jobs.json    : 10 complete jobs from jobs_final.json

Only "complete" records are picked (all main sections filled in), with a fixed
random seed so the same files come out every time.
"""

import json
import random

N = 10
SEED = 42


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save(path, records):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2, ensure_ascii=False, allow_nan=False)
    print(f"Saved {path} ({len(records)} records)")


def main():
    resumes = load("resumes_clean.json")
    complete = [r for r in resumes
                if r["summary"] and len(r["skills"]) >= 5 and r["education"]
                and r["experience"] and r["projects"]]
    save("sample_resumes.json", random.Random(SEED).sample(complete, min(N, len(complete))))

    jobs = load("jobs_final.json")
    complete = [j for j in jobs
                if len(j["required_skills"]) >= 3 and j["education"]
                and j["required_experience"]["min_years"] is not None]
    save("sample_jobs.json", random.Random(SEED).sample(complete, min(N, len(complete))))


if __name__ == "__main__":
    main()
