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
    import re
    from datetime import date, datetime

    intervals = []

    for experience in candidate_experience:
        duration = experience.get("duration", "")

        dates = re.findall(
            r"\d{4}-\d{2}-\d{2}",
            duration
        )

        if not dates:
            continue

        try:
            start_date = datetime.strptime(
                dates[0], "%Y-%m-%d"
            ).date()

            if len(dates) >= 2:
                end_date = datetime.strptime(
                    dates[1], "%Y-%m-%d"
                ).date()

            elif re.search(
                r"\b(present|current)\b",
                duration,
                re.IGNORECASE
            ):
                end_date = date.today()

            else:
                continue

        except ValueError:
            continue

        if start_date > date.today():
            continue

        if end_date < start_date:
            continue

        end_date = min(end_date, date.today())
        intervals.append((start_date, end_date))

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
    """Score education while recognizing explicit experience alternatives."""
    import re

    candidate_education = candidate.get("education", []) or []
    requirements = job.get("education", []) or []
    candidate_experience = candidate.get("experience", []) or []

    if not requirements:
        return 100.0

    def normalize(value):
        value = str(value or "").lower().strip()
        value = re.sub(r"[^a-z0-9 ]+", " ", value)
        return " ".join(value.split())

    def normalize_degree(value):
        value = re.sub(r"[^a-z0-9]+", "", str(value or "").lower())

        aliases = {
            "bachelor": "bachelor",
            "bachelors": "bachelor",
            "bsc": "bachelor",
            "bachelorofscience": "bachelor",
            "ba": "bachelor",
            "be": "bachelor",
            "beng": "bachelor",
            "btech": "bachelor",
            "bs": "bachelor",
            "master": "master",
            "masters": "master",
            "msc": "master",
            "masterofscience": "master",
            "ma": "master",
            "mba": "master",
            "mtech": "master",
            "meng": "master",
            "ms": "master",
            "phd": "doctorate",
            "doctorate": "doctorate",
        }
        return aliases.get(value, value)

    def has_relevant_software_experience():
        relevant_terms = (
            "software development",
            "software developer",
            "software engineer",
            "application development",
            "application developer",
            "java developer",
            "web developer",
            "backend developer",
            "frontend developer",
            "full stack developer",
            "api development",
            "microservices",
        )

        for experience in candidate_experience:
            text = normalize(
                " ".join([
                    str(experience.get("title", "")),
                    str(experience.get("description", "")),
                    str(experience.get("raw_text", "")),
                ])
            )
            if any(term in text for term in relevant_terms):
                return True

        return False

    def matches_requirement(education, requirement):
        candidate_degree = normalize_degree(education.get("degree", ""))
        required_degree = normalize_degree(requirement.get("degree", ""))

        candidate_field = normalize(education.get("field", ""))
        required_field = normalize(requirement.get("field", ""))

        degree_matches = (
            not required_degree
            or (
                candidate_degree
                and candidate_degree == required_degree
            )
        )

        field_options = [
            normalize(option)
            for option in re.split(
                r",|\bor\b",
                str(requirement.get("field", ""))
            )
            if normalize(option)
        ]

        field_matches = (
            not required_field
            or (
                candidate_field
                and any(
                    candidate_field == option
                    or candidate_field in option
                    or option in candidate_field
                    for option in field_options
                )
            )
        )

        # A direct degree-and-field match satisfies the requirement.
        if degree_matches and field_matches:
            return True

        # Only use the experience alternative when the job text
        # explicitly states that relevant software experience is an option.
        raw_text = normalize(requirement.get("raw_text", ""))
        has_experience_alternative = (
            "or relevant software development experience" in raw_text
            or "or equivalent software development experience" in raw_text
            or "relevant software development experience instead of" in raw_text
        )

        return (
            has_experience_alternative
            and has_relevant_software_experience()
        )

    matched = sum(
        1
        for requirement in requirements
        if any(
            matches_requirement(education, requirement)
            for education in candidate_education
        )
        or (
            "or relevant software development experience"
            in normalize(requirement.get("raw_text", ""))
            and has_relevant_software_experience()
        )
    )

    return round(matched / len(requirements) * 100, 2)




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