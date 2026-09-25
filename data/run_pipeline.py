"""
run_pipeline.py — Runs the whole data pipeline in order.

    python run_pipeline.py                 # full run, downloads the datasets
    python run_pipeline.py --skip-download # reuse resumes_raw.csv / jobs_clean.csv

Order:
    dataset.py      -> resumes_raw.csv            (download resumes, Hugging Face)
    clean.py        -> resumes_clean.json / .csv  (resumes in Sam's format)
    jobs.py         -> jobs_clean.csv             (download jobs, Kaggle; 457MB, local only)
    build_jobs.py   -> jobs_final.json / .csv     (5,000 jobs in Sam's format, 17MB)
    make_samples.py -> sample_resumes.json, sample_jobs.json (10 each, for testing)
    validate.py     -> checks everything; stops the pipeline if something is wrong

The live parsers (parse_resume.py, parse_jd.py) are not part of this batch run;
the backend calls them per upload.
"""

import os
import subprocess
import sys
import time

STEPS = [
    ("dataset.py", "resumes_raw.csv"),
    ("clean.py", None),
    ("jobs.py", "jobs_clean.csv"),
    ("build_jobs.py", None),
    ("make_samples.py", None),
    ("validate.py", None),
]


def main():
    skip_download = "--skip-download" in sys.argv
    total_start = time.time()

    for script, download_output in STEPS:
        if skip_download and download_output and os.path.exists(download_output):
            print(f"\n>>> Skipping {script} ({download_output} already exists)")
            continue
        print(f"\n>>> Running {script} ...")
        start = time.time()
        result = subprocess.run([sys.executable, script])
        if result.returncode != 0:
            print(f"\n!!! {script} failed (exit code {result.returncode}). Pipeline stopped.")
            sys.exit(result.returncode)
        print(f">>> {script} finished in {time.time() - start:.0f}s")

    print(f"\nPipeline complete in {(time.time() - total_start) / 60:.1f} min")


if __name__ == "__main__":
    main()
