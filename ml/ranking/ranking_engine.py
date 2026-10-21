import sys
from pathlib import Path

from sentence_transformers import SentenceTransformer

sys.path.append(
    str(Path(__file__).resolve().parents[1])
)

from matching.matcher import load_json
from matching.matching_engine import evaluate_candidate
from ranking.ranker import rank_candidates


MODEL_NAME = "all-MiniLM-L6-v2"


def evaluate_candidates(
    candidates,
    job,
    model
):
    results = []

    for candidate in candidates:
        result = evaluate_candidate(
            candidate,
            job,
            model
        )

        results.append(result)

    return rank_candidates(results)


def main():
    candidates = load_json(
        "sample_resumes.json"
    )

    jobs = load_json(
        "sample_jobs.json"
    )

    job = jobs[0]

    model = SentenceTransformer(
        MODEL_NAME
    )

    ranked_candidates = evaluate_candidates(
        candidates,
        job,
        model
    )

    print(
        "\nJob:",
        job["title"]
    )

    print(
        "\nCandidate Ranking"
    )

    print(
        "-----------------"
    )

    for candidate in ranked_candidates:
        print(
            f"\nRank {candidate['rank']}"
        )

        print(
            "Candidate:",
            candidate["candidate_id"]
        )

        print(
            "Overall Score:",
            candidate["overall_score"],
            "%"
        )

        print(
            "Score Breakdown:",
            candidate["score_breakdown"]
        )

        print(
            "Strengths:",
            candidate["explanation"]["strengths"]
        )

        print(
            "Matched Required Skills:",
            candidate["explanation"][
                "matched_required_skills"
            ]
        )

        print(
            "Missing Required Skills:",
            candidate["explanation"][
                "missing_required_skills"
            ]
        )

        print(
            "Matched Preferred Skills:",
            candidate["explanation"][
                "matched_preferred_skills"
            ]
        )

        print(
            "Missing Preferred Skills:",
            candidate["explanation"][
                "missing_preferred_skills"
            ]
        )


if __name__ == "__main__":
    main()