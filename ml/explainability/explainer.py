from matching.formatting import format_skill_list


def generate_explanation(result):
    score_breakdown = result["score_breakdown"]

    strengths = []
    skill_gaps = []

    matched_required = format_skill_list(
        result["matched_required_skills"]
    )

    matched_preferred = format_skill_list(
        result["matched_preferred_skills"]
    )

    missing_required = format_skill_list(
        result["missing_required_skills"]
    )

    missing_preferred = format_skill_list(
        result["missing_preferred_skills"]
    )

    if matched_required:
        strengths.append(
            "Matched Required Skills: "
            + ", ".join(matched_required)
        )

    if matched_preferred:
        strengths.append(
            "Matched Preferred Skills: "
            + ", ".join(matched_preferred)
        )

    required_years = result["required_experience"]
    candidate_years = result["candidate_experience"]

    if (
        required_years > 0
        and candidate_years >= required_years
    ):
        strengths.append(
            "Meets the required total years of experience"
        )

    strengths.append(
        "Semantic Similarity Score: "
        f"{score_breakdown['semantic_similarity']}%"
    )

    strengths.append(
        "TF-IDF Similarity Score: "
        f"{score_breakdown['tfidf_similarity']}%"
    )

    skill_gaps.extend(missing_required)
    skill_gaps.extend(missing_preferred)

    return {
        "strengths": strengths,
        "skill_gaps": skill_gaps,
        "matched_required_skills": matched_required,
        "missing_required_skills": missing_required,
        "matched_preferred_skills": matched_preferred,
        "missing_preferred_skills": missing_preferred,
    }
