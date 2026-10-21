# ml/matching/formatting.py

SKILL_DISPLAY_NAMES = {
    "python": "Python",
    "sql": "SQL",
    "nosql": "NoSQL",
    "machine learning": "Machine Learning",
    "deep learning": "Deep Learning",
    "artificial intelligence": "Artificial Intelligence",
    "natural language processing": "Natural Language Processing",
    "computer vision": "Computer Vision",
    "data science": "Data Science",
    "data analysis": "Data Analysis",
    "data structures": "Data Structures",
    "javascript": "JavaScript",
    "typescript": "TypeScript",
    "html": "HTML",
    "css": "CSS",
    "c": "C",
    "c++": "C++",
    "c#": "C#",
    "java": "Java",
    "power bi": "Power BI",
    "tableau": "Tableau",
    "aws": "AWS",
    "azure": "Azure",
    "gcp": "GCP",
    "scikit-learn": "scikit-learn",
    "pytorch": "PyTorch",
    "tensorflow": "TensorFlow",
    "fastapi": "FastAPI",
    "api": "API",
    "rest api": "REST API",
    "postgresql": "PostgreSQL",
    "mysql": "MySQL",
    "mongodb": "MongoDB",
    "react": "React",
    "node.js": "Node.js",
    "git": "Git",
    "github": "GitHub",
    "excel": "Microsoft Excel",
}


def format_skill_name(skill):
    """Return a readable display name for a skill."""
    if not isinstance(skill, str):
        return skill

    cleaned = skill.strip()

    if not cleaned:
        return cleaned

    return SKILL_DISPLAY_NAMES.get(
        cleaned.casefold(),
        cleaned.title()
    )


def format_skill_list(skills):
    """Format a list of skills for display."""
    if not isinstance(skills, list):
        return skills

    return [format_skill_name(skill) for skill in skills]