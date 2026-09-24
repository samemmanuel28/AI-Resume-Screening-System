def generate_explanation(result):
    score_breakdown = result["score_breakdown"]

    strengths = []
    skill_gaps = []

    matched_required = result[
        "matched_required_skills"
    ]

    matched_preferred = result[
        "matched_preferred_skills"
    ]

    missing_required = result[
        "missing_required_skills"
    ]

    missing_preferred = result[
        "missing_preferred_skills"
    ]

    if matched_required:
        strengths.append(
            "Matched required skills: "
            + ", ".join(matched_required)
        )

    if matched_preferred:
        strengths.append(
            "Matched preferred skills: "
            + ", ".join(matched_preferred)
        )

    if result["candidate_experience"] >= result[
        "required_experience"
    ]:
        strengths.append(
            "Meets the required experience "
            f"of {result['required_experience']} years"
        )

    if score_breakdown["semantic_similarity"] >= 50:
        strengths.append(
            "Good semantic similarity "
            f"({score_breakdown['semantic_similarity']}%)"
        )

    if score_breakdown["tfidf_similarity"] >= 50:
        strengths.append(
            "Good keyword similarity "
            f"({score_breakdown['tfidf_similarity']}%)"
        )

    skill_gaps.extend(
        missing_required
    )

    skill_gaps.extend(
        missing_preferred
    )

    return {
        "strengths": strengths,
        "skill_gaps": skill_gaps,
        "matched_required_skills":
            matched_required,
        "missing_required_skills":
            missing_required,
        "matched_preferred_skills":
            matched_preferred,
        "missing_preferred_skills":
            missing_preferred
    }