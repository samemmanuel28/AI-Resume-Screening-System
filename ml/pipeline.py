from sentence_transformers import SentenceTransformer

from matching.matching_engine import evaluate_candidate
from ranking.ranker import rank_candidates


MODEL_NAME = "all-MiniLM-L6-v2"

model = SentenceTransformer(
    MODEL_NAME
)


def run_resume_screening(
    candidates,
    job
):
    results = []

    for candidate in candidates:
        result = evaluate_candidate(
            candidate,
            job,
            model
        )

        result["candidate_name"] = candidate.get(
            "name",
            ""
        )

        results.append(result)

    return rank_candidates(
        results
    )