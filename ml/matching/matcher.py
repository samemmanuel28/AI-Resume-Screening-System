import json
import re
from datetime import datetime
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


def load_json(file_name):
    file_path = Path(__file__).parent / file_name

    with open(file_path, "r", encoding="utf-8") as file:
        return json.load(file)


def normalize_skill(skill):
    if isinstance(skill, dict):
        return skill.get("normalized", "").strip().lower()

    return skill.strip().lower()


def calculate_skill_match(candidate_skills, job_skills):
    candidate_skills = {
        normalize_skill(skill)
        for skill in candidate_skills
        if normalize_skill(skill)
    }

    job_skills = {
        normalize_skill(skill)
        for skill in job_skills
        if normalize_skill(skill)
    }

    matched_skills = sorted(
        candidate_skills.intersection(job_skills)
    )

    missing_skills = sorted(
        job_skills.difference(candidate_skills)
    )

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


def calculate_total_experience(candidate_experience):
    intervals = []

    for experience in candidate_experience:
        duration = experience.get("duration", "")

        dates = re.findall(
            r"\d{4}-\d{2}-\d{2}",
            duration
        )

        if len(dates) != 2:
            continue

        start_date = datetime.strptime(
            dates[0],
            "%Y-%m-%d"
        )

        end_date = datetime.strptime(
            dates[1],
            "%Y-%m-%d"
        )

        intervals.append(
            (start_date, end_date)
        )

    if not intervals:
        return 0.0

    intervals.sort(key=lambda interval: interval[0])

    merged_intervals = [intervals[0]]

    for start_date, end_date in intervals[1:]:
        last_start, last_end = merged_intervals[-1]

        if start_date <= last_end:
            if end_date > last_end:
                merged_intervals[-1] = (
                    last_start,
                    end_date
                )
        else:
            merged_intervals.append(
                (start_date, end_date)
            )

    total_days = sum(
        (end_date - start_date).days
        for start_date, end_date in merged_intervals
    )

    return total_days / 365.25


def calculate_experience_match(
    candidate_experience,
    required_experience,
    job_title,
    required_skills
):
    total_experience = calculate_total_experience(
    candidate_experience
)

    required_years = required_experience.get(
        "min_years",
        0
    )

    if required_years <= 0:
        years_score = 100.0
    else:
        years_score = min(
            (total_experience / required_years) * 100,
            100.0
        )

    job_title = job_title.lower()

    required_skills = [
        normalize_skill(skill)
        for skill in required_skills
        if normalize_skill(skill)
    ]

    relevance_scores = []

    for experience in candidate_experience:
        title = experience.get(
            "title",
            ""
        ).lower()

        description = experience.get(
            "description",
            ""
        ).lower()

        raw_text = experience.get(
            "raw_text",
            ""
        ).lower()

        experience_text = (
            title
            + " "
            + description
            + " "
            + raw_text
        )

        role_words = [
            word
            for word in job_title.split()
            if len(word) > 2
        ]

        role_matches = sum(
            word in title
            for word in role_words
        )

        role_score = (
            role_matches / len(role_words) * 100
            if role_words
            else 0
        )

        skill_matches = sum(
            skill in experience_text
            for skill in required_skills
        )

        technology_score = (
            skill_matches / len(required_skills) * 100
            if required_skills
            else 0
        )

        relevance_score = (
            role_score * 0.5
            + technology_score * 0.5
        )

        relevance_scores.append(
            relevance_score
        )

    relevance_score = (
        max(relevance_scores)
        if relevance_scores
        else 0
    )

    score = (
        years_score * 0.5
        + relevance_score * 0.5
    )

    return {
        "candidate_experience":
            round(total_experience, 2),
        "required_experience":
            required_years,
        "score":
            round(score, 2)
    }


def calculate_education_score(candidate, job):
    candidate_education = candidate.get(
        "education",
        []
    )

    required_education = job.get(
        "education",
        []
    )

    if not required_education:
        return 100.0

    candidate_values = []

    for education in candidate_education:
        degree = education.get(
            "degree",
            ""
        )

        field = education.get(
            "field",
            ""
        )

        candidate_values.append(
            degree.lower()
        )

        candidate_values.append(
            field.lower()
        )

    matched = 0

    for requirement in required_education:
        degree = requirement.get(
            "degree",
            ""
        ).lower()

        field = requirement.get(
            "field",
            ""
        ).lower()

        requirement_text = (
            degree + " " + field
        )

        if any(
            value and (
                value in requirement_text
                or requirement_text in value
            )
            for value in candidate_values
        ):
            matched += 1

    return round(
        (matched / len(required_education)) * 100,
        2
    )


def calculate_tfidf_similarity(candidate, job):
    candidate_text_parts = []

    candidate_text_parts.append(
        candidate.get("summary", "")
    )

    for skill in candidate.get("skills", []):
        candidate_text_parts.append(
            normalize_skill(skill)
        )

    for project in candidate.get(
        "projects",
        []
    ):
        candidate_text_parts.append(
            project.get("title", "")
        )

        candidate_text_parts.append(
            project.get("description", "")
        )

        candidate_text_parts.extend(
            project.get("technologies", [])
        )

    for experience in candidate.get(
        "experience",
        []
    ):
        candidate_text_parts.append(
            experience.get("title", "")
        )

        candidate_text_parts.append(
            experience.get("description", "")
        )

    candidate_text = " ".join(
        candidate_text_parts
    )

    job_text_parts = [
        job.get("title", ""),
        job.get("description", "")
    ]

    for skill in job.get(
        "required_skills",
        []
    ):
        job_text_parts.append(
            normalize_skill(skill)
        )

    for skill in job.get(
        "preferred_skills",
        []
    ):
        job_text_parts.append(
            normalize_skill(skill)
        )

    job_text = " ".join(
        job_text_parts
    )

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

    return round(
        float(similarity * 100),
        2
    )


def match_candidate(candidate, job):
    required_skill_result = calculate_skill_match(
        candidate.get("skills", []),
        job.get("required_skills", [])
    )

    preferred_skill_result = calculate_skill_match(
        candidate.get("skills", []),
        job.get("preferred_skills", [])
    )

    experience_result = calculate_experience_match(
        candidate.get("experience", []),
        job.get("required_experience", {}),
        job.get("title", ""),
        job.get("required_skills", [])
    )

    education_score = calculate_education_score(
        candidate,
        job
    )

    tfidf_score = calculate_tfidf_similarity(
        candidate,
        job
    )

    return {
        "candidate_id":
            candidate.get("candidate_id"),

        "job_id":
            job.get("job_id"),

        "required_skill_score":
            required_skill_result["match_percentage"],

        "preferred_skill_score":
            preferred_skill_result["match_percentage"],

        "experience_score":
            experience_result["score"],

        "education_score":
            education_score,

        "tfidf_score":
            tfidf_score,

        "matched_required_skills":
            required_skill_result["matched_skills"],

        "missing_required_skills":
            required_skill_result["missing_skills"],

        "matched_preferred_skills":
            preferred_skill_result["matched_skills"],

        "missing_preferred_skills":
            preferred_skill_result["missing_skills"],

        "candidate_experience":
            experience_result["candidate_experience"],

        "required_experience":
            experience_result["required_experience"]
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

    result = match_candidate(
        candidate,
        job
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
        "\nMatching Result"
    )

    print(
        "----------------"
    )

    print(
        "Required Skill Score:",
        result["required_skill_score"],
        "%"
    )

    print(
        "Preferred Skill Score:",
        result["preferred_skill_score"],
        "%"
    )

    print(
        "Experience Score:",
        result["experience_score"],
        "%"
    )

    print(
        "Education Score:",
        result["education_score"],
        "%"
    )

    print(
        "TF-IDF Score:",
        result["tfidf_score"],
        "%"
    )

    print(
        "\nMatched Required Skills:",
        result["matched_required_skills"]
    )

    print(
        "Missing Required Skills:",
        result["missing_required_skills"]
    )

    print(
        "Matched Preferred Skills:",
        result["matched_preferred_skills"]
    )

    print(
        "Missing Preferred Skills:",
        result["missing_preferred_skills"]
    )


if __name__ == "__main__":
    main()