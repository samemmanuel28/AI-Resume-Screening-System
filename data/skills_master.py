"""
skills_master.py — Skill vocabulary + normalization.

How matching works:
  1. make_key() tidies any text: lowercase, hyphens/underscores/slashes -> spaces,
     extra spaces collapsed, bullets and trailing punctuation removed.
     So "Machine-Learning.", "  machine_learning", "MACHINE LEARNING" -> "machine learning"
  2. Look the key up in SKILL_LOOKUP (built from SKILL_ALIASES + canonical names).
  3. If not found, try the "compact" key with spaces/dots removed,
     so "MachineLearning", "Node JS", "PowerBI" still match.

Add new aliases in natural form (e.g. "machine-learning") — they are
passed through make_key() automatically, so you don't have to worry about format.
"""

import re

from schema import is_missing

# ---------------------------------------------------------------------------
# alias (any spelling) -> canonical name
# Canonical names are also matched automatically; you don't need "python": "Python".
# ---------------------------------------------------------------------------
SKILL_ALIASES = {
    # --- Programming languages ---
    "python": "Python",
    "python3": "Python",
    "java": "Java",
    "js": "JavaScript",
    "javascript": "JavaScript",
    "ecmascript": "JavaScript",
    "es6": "JavaScript",
    "ts": "TypeScript",
    "typescript": "TypeScript",
    "c": "C",
    "c language": "C",
    "c programming": "C",
    "c++": "C++",
    "cpp": "C++",
    "c plus plus": "C++",
    "c#": "C#",
    "csharp": "C#",
    "c sharp": "C#",
    "go": "Go",
    "golang": "Go",
    "go language": "Go",
    "r": "R",
    "r programming": "R",
    "r language": "R",
    "rstudio": "R",
    "ruby": "Ruby",
    "ruby on rails": "Ruby on Rails",
    "rails": "Ruby on Rails",
    "ror": "Ruby on Rails",
    "php": "PHP",
    "swift": "Swift",
    "kotlin": "Kotlin",
    "scala": "Scala",
    "rust": "Rust",
    "matlab": "MATLAB",
    "perl": "Perl",
    "bash": "Shell Scripting",
    "shell": "Shell Scripting",
    "shell scripting": "Shell Scripting",
    "powershell": "PowerShell",
    "vba": "VBA",
    "dart": "Dart",
    "julia": "Julia",
    "html": "HTML",
    "html5": "HTML",
    "css": "CSS",
    "css3": "CSS",
    "sass": "Sass",
    "scss": "Sass",

    # --- Web / frameworks ---
    "react": "React",
    "reactjs": "React",
    "react.js": "React",
    "react native": "React Native",
    "angular": "Angular",
    "angularjs": "Angular",
    "vue": "Vue.js",
    "vuejs": "Vue.js",
    "vue.js": "Vue.js",
    "next.js": "Next.js",
    "nextjs": "Next.js",
    "node": "Node.js",
    "node.js": "Node.js",
    "nodejs": "Node.js",
    "express": "Express.js",
    "express.js": "Express.js",
    "expressjs": "Express.js",
    "django": "Django",
    "flask": "Flask",
    "fastapi": "FastAPI",
    "spring": "Spring",
    "spring boot": "Spring Boot",
    "springboot": "Spring Boot",
    ".net": ".NET",
    "dotnet": ".NET",
    "asp.net": "ASP.NET",
    "jquery": "jQuery",
    "bootstrap": "Bootstrap",
    "tailwind": "Tailwind CSS",
    "tailwind css": "Tailwind CSS",
    "rest": "REST APIs",
    "rest api": "REST APIs",
    "rest apis": "REST APIs",
    "restful": "REST APIs",
    "restful api": "REST APIs",
    "restful apis": "REST APIs",
    "graphql": "GraphQL",
    "redux": "Redux",
    "laravel": "Laravel",
    "flutter": "Flutter",

    # --- Data / AI / ML ---
    "ml": "Machine Learning",
    "machine learning": "Machine Learning",
    "dl": "Deep Learning",
    "deep learning": "Deep Learning",
    "ai": "Artificial Intelligence",
    "artificial intelligence": "Artificial Intelligence",
    "nlp": "Natural Language Processing",
    "natural language processing": "Natural Language Processing",
    "computer vision": "Computer Vision",
    "generative ai": "Generative AI",
    "genai": "Generative AI",
    "gen ai": "Generative AI",
    "llm": "Large Language Models",
    "llms": "Large Language Models",
    "large language models": "Large Language Models",
    "data science": "Data Science",
    "data analysis": "Data Analysis",
    "data analytics": "Data Analysis",
    "data visualization": "Data Visualization",
    "data visualisation": "Data Visualization",
    "data engineering": "Data Engineering",
    "data mining": "Data Mining",
    "statistics": "Statistics",
    "statistical analysis": "Statistics",
    "predictive modeling": "Predictive Modeling",
    "predictive modelling": "Predictive Modeling",
    "a/b testing": "A/B Testing",
    "etl": "ETL",
    "big data": "Big Data",
    "hadoop": "Hadoop",
    "spark": "Apache Spark",
    "apache spark": "Apache Spark",
    "pyspark": "Apache Spark",
    "airflow": "Apache Airflow",
    "apache airflow": "Apache Airflow",
    "kafka": "Apache Kafka",
    "apache kafka": "Apache Kafka",
    "tensorflow": "TensorFlow",
    "keras": "Keras",
    "pytorch": "PyTorch",
    "torch": "PyTorch",
    "scikit-learn": "Scikit-learn",
    "scikit learn": "Scikit-learn",
    "sklearn": "Scikit-learn",
    "numpy": "NumPy",
    "pandas": "Pandas",
    "matplotlib": "Matplotlib",
    "seaborn": "Seaborn",
    "opencv": "OpenCV",
    "nltk": "NLTK",
    "spacy": "spaCy",
    "hugging face": "Hugging Face",
    "huggingface": "Hugging Face",

    # --- Databases ---
    "sql": "SQL",
    "pl/sql": "PL/SQL",
    "t-sql": "T-SQL",
    "mysql": "MySQL",
    "postgresql": "PostgreSQL",
    "postgres": "PostgreSQL",
    "sqlite": "SQLite",
    "oracle": "Oracle Database",
    "oracle db": "Oracle Database",
    "oracle database": "Oracle Database",
    "sql server": "SQL Server",
    "mssql": "SQL Server",
    "microsoft sql server": "SQL Server",
    "mongodb": "MongoDB",
    "mongo": "MongoDB",
    "redis": "Redis",
    "cassandra": "Cassandra",
    "dynamodb": "DynamoDB",
    "elasticsearch": "Elasticsearch",
    "firebase": "Firebase",
    "snowflake": "Snowflake",
    "bigquery": "BigQuery",
    "nosql": "NoSQL",

    # --- Cloud / DevOps / tools ---
    "aws": "AWS",
    "amazon web services": "AWS",
    "azure": "Microsoft Azure",
    "microsoft azure": "Microsoft Azure",
    "gcp": "Google Cloud Platform",
    "google cloud": "Google Cloud Platform",
    "google cloud platform": "Google Cloud Platform",
    "docker": "Docker",
    "kubernetes": "Kubernetes",
    "k8s": "Kubernetes",
    "jenkins": "Jenkins",
    "ci/cd": "CI/CD",
    "cicd": "CI/CD",
    "terraform": "Terraform",
    "ansible": "Ansible",
    "linux": "Linux",
    "unix": "Unix",
    "git": "Git",
    "github": "GitHub",
    "gitlab": "GitLab",
    "bitbucket": "Bitbucket",
    "devops": "DevOps",
    "microservices": "Microservices",
    "jira": "Jira",
    "agile": "Agile",
    "scrum": "Scrum",
    "selenium": "Selenium",
    "unit testing": "Unit Testing",
    "pytest": "pytest",
    "jest": "Jest",
    "test automation": "Test Automation",
    "manual testing": "Manual Testing",
    "cybersecurity": "Cybersecurity",
    "cyber security": "Cybersecurity",
    "networking": "Networking",
    "tcp/ip": "TCP/IP",

    # --- BI / office / design ---
    "excel": "Excel",
    "microsoft excel": "Excel",
    "ms excel": "Excel",
    "advanced excel": "Excel",
    "power bi": "Power BI",
    "tableau": "Tableau",
    "looker": "Looker",
    "sas": "SAS",
    "spss": "SPSS",
    "microsoft office": "Microsoft Office",
    "ms office": "Microsoft Office",
    "powerpoint": "PowerPoint",
    "ms powerpoint": "PowerPoint",
    "salesforce": "Salesforce",
    "sap": "SAP",
    "figma": "Figma",
    "photoshop": "Adobe Photoshop",
    "adobe photoshop": "Adobe Photoshop",
    "autocad": "AutoCAD",

    # --- Business / general ---
    "project management": "Project Management",
    "product management": "Product Management",
    "communication": "Communication",
    "communication skills": "Communication",
    "leadership": "Leadership",
    "problem solving": "Problem Solving",
    "customer service": "Customer Service",
    "sales": "Sales",
    "marketing": "Marketing",
    "digital marketing": "Digital Marketing",
    "seo": "SEO",
    "search engine optimization": "SEO",
    "social media marketing": "Social Media Marketing",
    "accounting": "Accounting",
    "financial analysis": "Financial Analysis",
    "budgeting": "Budgeting",
}

# Canonical skills whose bare name is too ambiguous with normal English
# (e.g. "Excel" as in "excel at your job", "Go" the verb, "R" as a letter).
# In FREE TEXT (job descriptions, experience paragraphs) these are only matched
# via their specific phrases ("ms excel", "golang", "r programming"...).
# In a SKILLS LIST (one skill per item) they are matched normally.
AMBIGUOUS_BARE_NAMES = {"Excel", "Go", "R", "C", "Swift", "Rust", "Ruby",
                        "Julia", "Dart", "Spring"}

# Alias keys that must NOT be searched for in free text (same reason as above).
FREE_TEXT_UNSAFE_KEYS = {"excel", "go", "r", "c", "swift", "rust", "ruby", "julia",
                         "dart", "spring", "express", "rest", "shell", "node",
                         "spark", "torch", "ts", "dl", "oracle", "rails", "sas"}

MASTER_SKILLS = sorted(set(SKILL_ALIASES.values()))


# ---------------------------------------------------------------------------
# Normalization helpers
# ---------------------------------------------------------------------------
_SEPARATORS = re.compile(r"[-_\u2013\u2014/]+")          # - _ – — /
_SPACES = re.compile(r"\s+")
_LEFT_JUNK = " ,;:!?([{'\"•*·>\t"
_RIGHT_JUNK = " .,;:!?)]}'\"\t"


def make_key(text):
    """Turn any spelling into a comparable key: 'Machine-Learning.' -> 'machine learning'."""
    if not isinstance(text, str):
        return ""
    key = text.lower()
    key = _SEPARATORS.sub(" ", key)
    key = _SPACES.sub(" ", key)
    return key.strip(_LEFT_JUNK).rstrip(_RIGHT_JUNK).strip()


def _compact(key):
    return re.sub(r"[\s.]", "", key)


def _build_lookups():
    lookup = {}
    for alias, canonical in SKILL_ALIASES.items():
        lookup.setdefault(make_key(alias), canonical)
    for canonical in MASTER_SKILLS:
        lookup.setdefault(make_key(canonical), canonical)
    compact = {}
    for key, canonical in lookup.items():
        compact.setdefault(_compact(key), canonical)
    return lookup, compact


SKILL_LOOKUP, _COMPACT_LOOKUP = _build_lookups()


def canonical_skill(text):
    """Return the canonical name for a skill string, or None if unknown."""
    key = make_key(text)
    if not key:
        return None
    return SKILL_LOOKUP.get(key) or _COMPACT_LOOKUP.get(_compact(key))


def normalize_skill(text):
    """
    One skill string -> {"raw": original text, "normalized": canonical name}.
    Unknown skills are KEPT: normalized = tidied original (useful for semantic matching).
    Returns None for empty/garbage input.
    """
    if not isinstance(text, str) or is_missing(text):
        return None
    raw = text.strip()
    key = make_key(raw)
    if not key:
        return None
    canonical = canonical_skill(raw)
    if canonical is None:
        canonical = _SPACES.sub(" ", raw.strip(_LEFT_JUNK).rstrip(_RIGHT_JUNK))
    return {"raw": raw, "normalized": canonical}


def normalize_skill_list(items):
    """List of skill strings -> de-duplicated list of {"raw", "normalized"}."""
    result, seen = [], set()
    for item in items or []:
        entry = normalize_skill(item)
        if entry is None:
            continue
        dedupe_key = entry["normalized"].lower()
        if dedupe_key not in seen:
            seen.add(dedupe_key)
            result.append(entry)
    return result


# ---------------------------------------------------------------------------
# Self-test: python skills_master.py
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    tests = ["ML", "machine-learning", "Machine Learning.", "MachineLearning",
             "machine_learning", "• Python", "Node JS", "node.js", "React.JS",
             "scikit learn", "Sklearn", "PowerBI", "MS-Excel", "Golang", "R",
             "C++", "c#", "CI/CD", "Salesforce CRM", "   ", None]
    for t in tests:
        print(f"{t!r:22} -> {normalize_skill(t)}")
    print("\nDe-duplicated list:",
          normalize_skill_list(["ML", "machine learning", "Python", "python3", "nan"]))
    print(f"\n{len(MASTER_SKILLS)} canonical skills, {len(SKILL_LOOKUP)} lookup keys")