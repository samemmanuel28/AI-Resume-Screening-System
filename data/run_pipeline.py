"""
Full data pipeline for Sannidhi's part of the AI Resume Screening System.
Run this single file to regenerate all cleaned datasets from scratch.

Order matters:
1. dataset.py         -> downloads resumes, saves resumes_raw.csv
2. jobs.py             -> downloads job postings, saves jobs_clean.csv (raw cleaning)
3. clean.py            -> cleans + structures resumes, saves resumes_clean.csv
4. skills_mapping.py   -> normalizes resume skills
5. job_skills.py       -> extracts + normalizes skills from job descriptions
6. validate.py         -> sanity-checks both final files
"""

import subprocess
import sys

STEPS = [
    ("dataset.py", "Downloading resumes dataset"),
    ("jobs.py", "Downloading and cleaning job postings"),
    ("clean.py", "Cleaning and structuring resumes"),
    ("skills_mapping.py", "Normalizing resume skills"),
    ("job_skills.py", "Extracting and normalizing job skills"),
    ("validate.py", "Validating final datasets"),
]

for script, description in STEPS:
    print("\n" + "=" * 60)
    print(f"STEP: {description} ({script})")
    print("=" * 60)
    result = subprocess.run([sys.executable, script])
    if result.returncode != 0:
        print(f"\n❌ Pipeline stopped: {script} failed.")
        sys.exit(1)

print("\n" + "=" * 60)
print("✅ Pipeline complete. Final files: resumes_clean.csv, jobs_clean.csv")
print("=" * 60)