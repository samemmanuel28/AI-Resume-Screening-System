def rank_candidates(candidate_results):
    ranked_candidates = sorted(
        candidate_results,
        key=lambda candidate: candidate["overall_score"],
        reverse=True
    )

    for index, candidate in enumerate(ranked_candidates, start=1):
        candidate["rank"] = index

    return ranked_candidates