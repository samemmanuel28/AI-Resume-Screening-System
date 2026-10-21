
import pytest

from ml.ranking.scorer import calculate_overall_score


def test_weighted_score():
    score = calculate_overall_score(
        required_skill_score=80,
        preferred_skill_score=40,
        experience_score=100,
        education_score=80,
        tfidf_score=70,
        semantic_score=60,
    )

    assert score == 74.5


def test_score_rejects_out_of_range_values():
    with pytest.raises(ValueError):
        calculate_overall_score(
            required_skill_score=120,
            preferred_skill_score=40,
            experience_score=100,
            education_score=80,
            tfidf_score=70,
            semantic_score=60,
        )
