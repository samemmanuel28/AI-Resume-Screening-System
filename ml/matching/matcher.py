import json
from pathlib import Path
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

def load_json(file_name):
    file_path = Path(__file__).parent / file_name

    with open(file_path, "r", encoding="utf-8") as file:
        return json.load(file)


def normalize_skill(skill):
    return skill.strip().lower()


def calculate_skill_match(candidate_skills, job_skills):
    candidate_skills = {
        normalize_skill(skill)
        for skill in candidate_skills
    }

    job_skills = {
        normalize_skill(skill)
        for skill in job_skills
    }

    matched_skills = sorted(candidate_skills.intersection(job_skills))
    missing_skills = sorted(job_skills.difference(candidate_skills))

    if not job_skills:
        match_percentage = 0.0
    else:
        match_percentage = (
            len(matched_skills) / len(job_skills)
        ) * 100

    return {
        "matched_skills": matched_skills,
        "missing_skills": missing_skills,
        "match_percentage": round(match_percentage, 2)
    }


def calculate_experience_match(
    candidate_experience,
    required_experience
):

    total_experience = sum(
        experience.get("years", 0)
        for experience in candidate_experience
    )

    if required_experience <= 0:
        score = 100.0
    else:
        score = min(
            (total_experience / required_experience) * 100,
            100.0
        )

    return {
        "candidate_experience": total_experience,
        "required_experience": required_experience,
        "score": round(score, 2)
    }

def calculate_tfidf_similarity(candidate, job):
    """
    Calculate classical text similarity between the candidate
    profile and the job description using TF-IDF.
    """

    candidate_text_parts = []

    candidate_text_parts.extend(candidate.get("skills", []))

    for project in candidate.get("projects", []):
        candidate_text_parts.append(
            project.get("title", "")
        )
        candidate_text_parts.append(
            project.get("description", "")
        )

    for experience in candidate.get("experience", []):
        candidate_text_parts.append(
            experience.get("role", "")
        )

    candidate_text = " ".join(candidate_text_parts)

    job_text = job.get("description", "")

    vectorizer = TfidfVectorizer(
        stop_words="english"
    )

    vectors = vectorizer.fit_transform(
        [candidate_text, job_text]
    )

    similarity = cosine_similarity(
        vectors[0:1],
        vectors[1:2]
    )[0][0]

    return round(float(similarity * 100), 2)


def main():
    candidate = load_json("candidate_sample.json")
    job = load_json("job_sample.json")

    required_skill_result = calculate_skill_match(
        candidate["skills"],
        job["required_skills"]
    )

    preferred_skill_result = calculate_skill_match(
        candidate["skills"],
        job["preferred_skills"]
    )

    experience_result = calculate_experience_match(
        candidate["experience"],
        job["required_experience"]
    )

    tfidf_score = calculate_tfidf_similarity(
        candidate,
        job
    )

    print("\nCandidate:", candidate["name"])
    print("Job:", job["title"])

    print("\nRequired Skills")
    print("----------------")
    print(
        "Matched:",
        required_skill_result["matched_skills"]
    )
    print(
        "Missing:",
        required_skill_result["missing_skills"]
    )
    print(
        "Match:",
        required_skill_result["match_percentage"],
        "%"
    )

    print("\nPreferred Skills")
    print("----------------")
    print(
        "Matched:",
        preferred_skill_result["matched_skills"]
    )
    print(
        "Missing:",
        preferred_skill_result["missing_skills"]
    )
    print(
        "Match:",
        preferred_skill_result["match_percentage"],
        "%"
    )

    print("\nExperience")
    print("----------------")
    print(
        "Candidate:",
        experience_result["candidate_experience"],
        "year(s)"
    )
    print(
        "Required:",
        experience_result["required_experience"],
        "year(s)"
    )
    print(
        "Score:",
        experience_result["score"],
        "%"
    )
    print("\nClassical TF-IDF Similarity")
    print("----------------")
    print("Similarity:", tfidf_score, "%")


if __name__ == "__main__":
    main()