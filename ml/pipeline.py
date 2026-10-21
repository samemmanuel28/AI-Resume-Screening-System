from matching.fastembed_adapter import FastEmbedAdapter
from matching.matching_engine import evaluate_candidate
from ranking.ranker import rank_candidates
from matching.formatting import format_skill_list


# Initialize once per Python process and reuse across ranking requests.
model = FastEmbedAdapter()


def format_ranking_results(results):
    """Format skill fields in ranked results for frontend display."""

    skill_fields = (
        "matched_skills",
        "missing_skills",
        "matched_required_skills",
        "missing_required_skills",
        "matched_preferred_skills",
        "missing_preferred_skills",
        "skill_gaps",
    )

    for result in results:
        for field in skill_fields:
            if field in result:
                result[field] = format_skill_list(
                    result[field]
                )

    return results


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

    ranked_results = rank_candidates(results)

    return format_ranking_results(ranked_results)
