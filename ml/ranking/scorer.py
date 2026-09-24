def calculate_overall_score(
    required_skill_score,
    preferred_skill_score,
    experience_score,
    education_score,
    tfidf_score,
    semantic_score
):
    overall_score = (
        required_skill_score * 0.30
        + semantic_score * 0.25
        + tfidf_score * 0.15
        + experience_score * 0.15
        + preferred_skill_score * 0.05
        + education_score * 0.10
    )

    return round(overall_score, 2)


def score_candidate(matching_result, semantic_result):
    overall_score = calculate_overall_score(
        matching_result["required_skill_score"],
        matching_result["preferred_skill_score"],
        matching_result["experience_score"],
        matching_result["education_score"],
        matching_result["tfidf_score"],
        semantic_result["semantic_score"]
    )

    return {
        "candidate_id": matching_result["candidate_id"],
        "job_id": matching_result["job_id"],
        "overall_score": overall_score,
        "score_breakdown": {
            "required_skills": matching_result["required_skill_score"],
            "preferred_skills": matching_result["preferred_skill_score"],
            "experience": matching_result["experience_score"],
            "education": matching_result["education_score"],
            "tfidf_similarity": matching_result["tfidf_score"],
            "semantic_similarity": semantic_result["semantic_score"]
        }
    }