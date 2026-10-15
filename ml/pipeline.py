
from matching.fastembed_adapter import FastEmbedAdapter
from matching.matching_engine import evaluate_candidate
from ranking.ranker import rank_candidates


# Initialize once per Python process and reuse across ranking requests.
model = FastEmbedAdapter()


def run_resume_screening(candidates, job):
    results = []

    for candidate in candidates:
        result = evaluate_candidate(
            candidate,
            job,
            model
        )

        result["candidate_name"] = candidate.get("name", "")
        results.append(result)

    return rank_candidates(results)
