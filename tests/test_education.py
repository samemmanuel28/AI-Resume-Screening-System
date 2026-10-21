
from ml.matching.matcher import calculate_education_score


def test_bsc_matches_bachelors_requirement():
    candidate = {
        "education": [
            {"degree": "BSc", "field": "Computer Science"}
        ]
    }
    job = {
        "education": [
            {
                "degree": "Bachelor's",
                "field": "Computer Science, Engineering",
            }
        ]
    }

    assert calculate_education_score(candidate, job) == 100.0


def test_msc_does_not_match_bachelors_requirement():
    candidate = {
        "education": [
            {"degree": "MSc", "field": "Computer Science"}
        ]
    }
    job = {
        "education": [
            {
                "degree": "Bachelor's",
                "field": "Computer Science",
            }
        ]
    }

    assert calculate_education_score(candidate, job) == 0.0


def test_unrelated_field_does_not_match():
    candidate = {
        "education": [
            {"degree": "BSc", "field": "Physics"}
        ]
    }
    job = {
        "education": [
            {
                "degree": "Bachelor's",
                "field": "Computer Science",
            }
        ]
    }

    assert calculate_education_score(candidate, job) == 0.0


def test_no_education_requirement_returns_full_score():
    candidate = {"education": []}
    job = {"education": []}

    assert calculate_education_score(candidate, job) == 100.0


def test_candidate_can_match_one_of_multiple_fields():
    candidate = {
        "education": [
            {"degree": "BSc", "field": "Engineering"}
        ]
    }
    job = {
        "education": [
            {
                "degree": "Bachelor's",
                "field": "Computer Science, Engineering",
            }
        ]
    }

    assert calculate_education_score(candidate, job) == 100.0


def test_relevant_software_experience_can_replace_degree():
    candidate = {
        "education": [
            {"degree": "MSc", "field": "Computer Science"}
        ],
        "experience": [
            {
                "title": "Java Developer",
                "description": (
                    "Implemented RESTful APIs and microservices. "
                    "Managed cloud infrastructure and CI/CD pipelines."
                ),
                "raw_text": "Java Developer",
            }
        ],
    }

    job = {
        "education": [
            {
                "degree": "Bachelor's",
                "field": "Computer Science, Engineering",
                "raw_text": (
                    "B.S. degree in Computer Science, Engineering "
                    "or related field, or relevant software "
                    "development experience"
                ),
            }
        ]
    }

    assert calculate_education_score(candidate, job) == 100.0
