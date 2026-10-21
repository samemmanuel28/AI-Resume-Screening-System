import json
from pathlib import Path

from sklearn.metrics.pairwise import cosine_similarity


MODEL_NAME = "all-MiniLM-L6-v2"


def load_json(file_name):
    file_path = Path(__file__).parent / file_name

    with open(file_path, "r", encoding="utf-8") as file:
        return json.load(file)


def normalize_skill(skill):
    if isinstance(skill, dict):
        return skill.get("normalized", "").strip()

    return skill.strip()


def build_candidate_text(candidate):
    text_parts = []

    text_parts.append(candidate.get("summary", ""))

    for skill in candidate.get("skills", []):
        text_parts.append(
            normalize_skill(skill)
        )

    for education in candidate.get("education", []):
        text_parts.append(
            education.get("degree", "")
        )
        text_parts.append(
            education.get("field", "")
        )

    for experience in candidate.get("experience", []):
        text_parts.append(
            experience.get("title", "")
        )
        text_parts.append(
            experience.get("description", "")
        )

    for project in candidate.get("projects", []):
        text_parts.append(
            project.get("title", "")
        )
        text_parts.append(
            project.get("description", "")
        )
        text_parts.extend(
            project.get("technologies", [])
        )

    for certification in candidate.get(
        "certifications",
        []
    ):
        if isinstance(certification, dict):
            text_parts.append(
                certification.get("name", "")
            )
        else:
            text_parts.append(
                certification
            )

    return " ".join(
        str(part)
        for part in text_parts
        if part
    )


def build_job_text(job):
    text_parts = []

    text_parts.append(
        job.get("title", "")
    )

    text_parts.append(
        job.get("description", "")
    )

    for skill in job.get(
        "required_skills",
        []
    ):
        text_parts.append(
            normalize_skill(skill)
        )

    for skill in job.get(
        "preferred_skills",
        []
    ):
        text_parts.append(
            normalize_skill(skill)
        )

    for education in job.get(
        "education",
        []
    ):
        text_parts.append(
            education.get("degree", "")
        )
        text_parts.append(
            education.get("field", "")
        )

    required_experience = job.get(
        "required_experience",
        {}
    )

    if isinstance(required_experience, dict):
        text_parts.append(
            required_experience.get(
                "raw_text",
                ""
            )
        )

    return " ".join(
        str(part)
        for part in text_parts
        if part
    )



def calculate_semantic_similarity(
    candidate_text,
    job_text,
    model
):
    if not candidate_text.strip() or not job_text.strip():
        return 0.0

    embeddings = model.encode(
        [candidate_text, job_text],
        normalize_embeddings=True
    )

    similarity = float(
        embeddings[0] @ embeddings[1]
    )

    # Keep the reported similarity between 0 and 100.
    similarity = max(0.0, min(1.0, similarity))

    return round(similarity * 100, 2)



def semantic_match_candidate(
    candidate,
    job,
    model
):
    candidate_text = build_candidate_text(
        candidate
    )

    job_text = build_job_text(
        job
    )

    similarity_score = calculate_semantic_similarity(
        candidate_text,
        job_text,
        model
    )

    return {
        "candidate_id":
            candidate.get("candidate_id"),

        "job_id":
            job.get("job_id"),

        "semantic_score":
            similarity_score
    }


def main():
    candidates = load_json(
        "sample_resumes.json"
    )

    jobs = load_json(
        "sample_jobs.json"
    )

    candidate = candidates[0]
    job = jobs[0]

    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(
        MODEL_NAME
    )

    result = semantic_match_candidate(
        candidate,
        job,
        model
    )

    print(
        "\nCandidate:",
        candidate["name"]
    )

    print(
        "Job:",
        job["title"]
    )

    print(
        "\nSemantic Matching Result"
    )

    print(
        "------------------------"
    )

    print(
        "Semantic Similarity:",
        result["semantic_score"],
        "%"
    )


if __name__ == "__main__":
    main()