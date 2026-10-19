from ml.matching.matcher import calculate_experience_match


def test_none_min_years_does_not_crash():
    result = calculate_experience_match(
        candidate_experience=[],
        required_experience={"min_years": None},
        job_title="Data Scientist",
        required_skills=["Python"],
    )

    assert result["required_experience"] == 0
    assert result["score"] == 50.0


def test_missing_min_years_defaults_to_zero():
    result = calculate_experience_match(
        candidate_experience=[],
        required_experience={},
        job_title="Data Scientist",
        required_skills=["Python"],
    )

    assert result["required_experience"] == 0
    assert result["score"] == 50.0


def test_none_required_experience_does_not_crash():
    result = calculate_experience_match(
        candidate_experience=[],
        required_experience=None,
        job_title="Data Scientist",
        required_skills=["Python"],
    )

    assert result["required_experience"] == 0
    assert result["score"] == 50.0


def test_valid_min_years_is_preserved():
    result = calculate_experience_match(
        candidate_experience=[],
        required_experience={"min_years": 3},
        job_title="Data Scientist",
        required_skills=["Python"],
    )

    assert result["required_experience"] == 3
    assert result["score"] == 0.0