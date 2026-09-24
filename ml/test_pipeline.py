import json

from matching.matcher import load_json
from pipeline import run_resume_screening


def main():
    candidates = load_json(
        "sample_resumes.json"
    )

    jobs = load_json(
        "sample_jobs.json"
    )

    job = jobs[0]

    results = run_resume_screening(
        candidates,
        job
    )

    print(
        json.dumps(
            results[0],
            indent=4
        )
    )


if __name__ == "__main__":
    main()