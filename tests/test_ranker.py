
from ml.ranking.ranker import rank_candidates


def test_candidates_are_sorted_descending():
    candidates = [
        {"candidate_id": "C3", "overall_score": 30.0},
        {"candidate_id": "C1", "overall_score": 80.0},
        {"candidate_id": "C2", "overall_score": 55.0},
    ]

    ranked = rank_candidates(candidates)

    assert [
        candidate["candidate_id"]
        for candidate in ranked
    ] == ["C1", "C2", "C3"]

    assert [
        candidate["rank"]
        for candidate in ranked
    ] == [1, 2, 3]
