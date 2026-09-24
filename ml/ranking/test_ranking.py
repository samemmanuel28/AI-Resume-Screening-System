from ranker import rank_candidates


candidate_results = [
    {
        "candidate_id": "C001",
        "overall_score": 72.57
    },
    {
        "candidate_id": "C002",
        "overall_score": 84.20
    },
    {
        "candidate_id": "C003",
        "overall_score": 68.40
    },
    {
        "candidate_id": "C004",
        "overall_score": 91.35
    }
]


ranked_candidates = rank_candidates(
    candidate_results
)


print("Candidate Ranking")
print("-----------------")

for candidate in ranked_candidates:
    print(
        "Rank:",
        candidate["rank"],
        "| Candidate:",
        candidate["candidate_id"],
        "| Score:",
        candidate["overall_score"]
    )