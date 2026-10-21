import sys
from pathlib import Path


sys.path.append(
    str(Path(__file__).resolve().parents[1])
)

from matching.matcher import (
    load_json,
    match_candidate
)

from matching.semantic_matcher import (
    semantic_match_candidate
)

from ranking.scorer import (
    score_candidate
)

from explainability.explainer import (
    generate_explanation
)


MODEL_NAME = "all-MiniLM-L6-v2"


def evaluate_candidate(
    candidate,
    job,
    model
):
    matching_result = match_candidate(
        candidate,
        job
    )

    semantic_result = semantic_match_candidate(
        candidate,
        job,
        model
    )

    score_result = score_candidate(
        matching_result,
        semantic_result
    )

    result = {
        **score_result,

        "matched_required_skills":
            matching_result[
                "matched_required_skills"
            ],

        "missing_required_skills":
            matching_result[
                "missing_required_skills"
            ],

        "matched_preferred_skills":
            matching_result[
                "matched_preferred_skills"
            ],

        "missing_preferred_skills":
            matching_result[
                "missing_preferred_skills"
            ],

        "candidate_experience":
            matching_result[
                "candidate_experience"
            ],

        "required_experience":
            matching_result[
                "required_experience"
            ]
    }

    explanation = generate_explanation(
        result
    )

    result["explanation"] = explanation

    return result


def main():
    candidates = load_json(
        "sample_resumes.json"
    )

    jobs = load_json(
        "sample_jobs.json"
    )

    candidate = candidates[0]
    job = jobs[0]
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(
        MODEL_NAME
    )

    result = evaluate_candidate(
        candidate,
        job,
        model
    )

    print(
        "\nCandidate:",
        candidate["name"]
    )

    print(
        "Job:",
        job["title"]
    )

    print(
        "\nOverall Score:",
        result["overall_score"],
        "%"
    )

    print(
        "\nScore Breakdown:"
    )

    print(
        result["score_breakdown"]
    )

    print(
        "\nExplanation:"
    )

    print(
        result["explanation"]
    )


if __name__ == "__main__":
    main()