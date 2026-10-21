
import json
import os
import sys
import time
import threading
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[1]
ML_DIR = ROOT / "ml"

sys.path.insert(0, str(ML_DIR))

process = psutil.Process(os.getpid())
peak_rss = 0
stop_sampler = threading.Event()


def current_rss_mb():
    return process.memory_info().rss / (1024 * 1024)


def sample_memory():
    global peak_rss

    while not stop_sampler.is_set():
        try:
            peak_rss = max(peak_rss, process.memory_info().rss)
        except psutil.Error:
            pass

        stop_sampler.wait(0.05)


def report_memory(label):
    print(f"{label}: {current_rss_mb():.1f} MiB")


def main():
    global peak_rss

    peak_rss = process.memory_info().rss
    sampler = threading.Thread(target=sample_memory, daemon=True)
    sampler.start()

    started = time.perf_counter()
    report_memory("Before loading ML pipeline")

    try:
        # Importing pipeline loads SentenceTransformer in the current implementation.
        from pipeline import run_resume_screening

        report_memory("After loading ML pipeline")

        resumes_path = ML_DIR / "matching" / "sample_resumes.json"
        jobs_path = ML_DIR / "matching" / "sample_jobs.json"

        if not resumes_path.exists() or not jobs_path.exists():
            raise FileNotFoundError(
                "Expected sample_resumes.json and sample_jobs.json "
                f"in the project root: {ROOT}"
            )

        with resumes_path.open("r", encoding="utf-8") as file:
            candidates = json.load(file)

        with jobs_path.open("r", encoding="utf-8") as file:
            jobs = json.load(file)

        if not candidates or not jobs:
            raise ValueError("The sample resumes or jobs file is empty.")

        job = jobs[0]
        report_memory("Before ranking")

        ranking_started = time.perf_counter()
        results = run_resume_screening(candidates, job)
        ranking_seconds = time.perf_counter() - ranking_started

        report_memory("After ranking")

        print(f"\nJob: {job.get('title', 'Unknown')}")
        print(f"Candidates: {len(candidates)}")
        print(f"Results returned: {len(results)}")
        print(f"Ranking time: {ranking_seconds:.2f} seconds")

        print("\nTop 3 results:")
        for result in results[:3]:
            print(
                f"  {result.get('candidate_id', 'Unknown')} | "
                f"{result.get('candidate_name', 'Unknown')} | "
                f"{result.get('overall_score', 'N/A')}"
            )

    finally:
        stop_sampler.set()
        sampler.join()
        peak_rss = max(peak_rss, process.memory_info().rss)

        print(f"\nPeak process memory: {peak_rss / (1024 * 1024):.1f} MiB")
        print(f"Total elapsed time: {time.perf_counter() - started:.2f} seconds")


if __name__ == "__main__":
    main()
