"""
schema.py — Single source of truth for the output format Sam's matching code expects.

Every resume / job we output MUST go through build_resume() / build_job(). That guarantees:
  - every predefined label is always present (no missing keys)
  - no extra/unexpected labels (predefined columns only)
  - missing values (None, NaN, "nan", "", "null"...) become safe defaults ("" or [])
  - output is always valid JSON (NaN is blocked — a likely cause of Sam's crash)
"""

import copy
import hashlib
import json

# Values we treat as "missing" when they show up as text
MISSING_MARKERS = {"", "nan", "none", "null", "n/a", "na", "-", "[]", "{}"}

# ---------------------------------------------------------------------------
# Item templates (shape of each entry inside a list field)
# ---------------------------------------------------------------------------
SKILL_ITEM = {"raw": "", "normalized": ""}          # raw kept for semantic matching
EDUCATION_ITEM = {"degree": "", "field": "", "institution": "", "year": "", "raw_text": ""}
EXPERIENCE_ITEM = {"title": "", "company": "", "duration": "", "description": "", "raw_text": ""}
PROJECT_ITEM = {"title": "", "description": "", "technologies": [], "raw_text": ""}
CERTIFICATION_ITEM = {"name": "", "issuer": "", "year": "", "raw_text": ""}
JOB_EDUCATION_ITEM = {"degree": "", "field": "", "raw_text": ""}

# ---------------------------------------------------------------------------
# Top-level templates (Sam's predefined labels)
# ---------------------------------------------------------------------------
RESUME_TEMPLATE = {
    "candidate_id": "",
    "name": "",
    "summary": "",
    "skills": [],
    "education": [],
    "experience": [],
    "projects": [],
    "certifications": [],
}

JOB_TEMPLATE = {
    "job_id": "",
    "title": "",
    "required_skills": [],
    "preferred_skills": [],
    "required_experience": {"min_years": None, "raw_text": ""},  # min_years: number or null
    "education": [],
    "description": "",
}

# list field -> (item template, key that a plain string goes into)
RESUME_LIST_ITEMS = {
    "skills": (SKILL_ITEM, "raw"),
    "education": (EDUCATION_ITEM, "raw_text"),
    "experience": (EXPERIENCE_ITEM, "raw_text"),
    "projects": (PROJECT_ITEM, "raw_text"),
    "certifications": (CERTIFICATION_ITEM, "raw_text"),
}

JOB_LIST_ITEMS = {
    "required_skills": (SKILL_ITEM, "raw"),
    "preferred_skills": (SKILL_ITEM, "raw"),
    "education": (JOB_EDUCATION_ITEM, "raw_text"),
}


# ---------------------------------------------------------------------------
# Missing-data helpers
# ---------------------------------------------------------------------------
def is_missing(value):
    """True for None, NaN (float/numpy/pandas), empty containers, and 'nan'-like strings."""
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip().lower() in MISSING_MARKERS
    if isinstance(value, (list, dict, tuple, set)):
        return len(value) == 0
    try:
        if value != value:          # NaN is the only value not equal to itself
            return True
    except TypeError:               # pandas.NA raises here
        return True
    return False


def _to_number(value):
    try:
        num = float(value)
        return None if num != num else (int(num) if num.is_integer() else num)
    except (TypeError, ValueError):
        return None


def clean_value(value, default):
    """Coerce value to the same type as default; fall back to default if missing/broken."""
    if is_missing(value):
        return copy.deepcopy(default)

    if isinstance(default, str):
        return str(value).strip()

    if isinstance(default, list):
        if isinstance(value, str):                      # e.g. JSON string from a CSV
            try:
                value = json.loads(value)
            except (json.JSONDecodeError, TypeError):
                value = [value]
        if isinstance(value, (tuple, set)):
            value = list(value)
        if not isinstance(value, list):
            value = [value]
        return [v for v in value if not is_missing(v)]

    if isinstance(default, dict):
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except (json.JSONDecodeError, TypeError):
                return copy.deepcopy(default)
        if not isinstance(value, dict):
            return copy.deepcopy(default)
        return fill_template(default, value)

    if default is None:                                  # numeric fields like min_years
        return _to_number(value)

    return value


def fill_template(template, data):
    """Return a dict with exactly the template's keys; extra keys are dropped."""
    data = data if isinstance(data, dict) else {}
    return {key: clean_value(data.get(key), default) for key, default in template.items()}


def _clean_items(items, item_template, primary_key):
    cleaned = []
    for item in items:
        if not isinstance(item, dict):
            item = {primary_key: item}
        entry = fill_template(item_template, item)
        if any(not is_missing(v) for v in entry.values()):   # drop fully empty entries
            cleaned.append(entry)
    return cleaned


# ---------------------------------------------------------------------------
# IDs
# ---------------------------------------------------------------------------
def sequential_id(prefix, n):
    """For datasets: sequential_id('CAND', 1) -> 'CAND-000001'."""
    return f"{prefix}-{n:06d}"


def content_id(prefix, record):
    """For live uploads: same content always gets the same ID (helps catch duplicates)."""
    payload = json.dumps(record, sort_keys=True, ensure_ascii=False)
    return f"{prefix}-{hashlib.sha1(payload.encode('utf-8')).hexdigest()[:10].upper()}"


# ---------------------------------------------------------------------------
# Builders — use these everywhere
# ---------------------------------------------------------------------------
def build_resume(data, candidate_id=None):
    record = fill_template(RESUME_TEMPLATE, data)
    for field, (tmpl, primary) in RESUME_LIST_ITEMS.items():
        record[field] = _clean_items(record[field], tmpl, primary)
    if candidate_id:
        record["candidate_id"] = candidate_id
    if not record["candidate_id"]:
        record["candidate_id"] = content_id("CAND", record)
    return record


def build_job(data, job_id=None):
    record = fill_template(JOB_TEMPLATE, data)
    for field, (tmpl, primary) in JOB_LIST_ITEMS.items():
        record[field] = _clean_items(record[field], tmpl, primary)
    if job_id:
        record["job_id"] = str(job_id)
    if not record["job_id"]:
        record["job_id"] = content_id("JOB", record)
    return record


def to_json(record, indent=2):
    """Strict JSON: raises instead of silently writing NaN/Infinity."""
    return json.dumps(record, ensure_ascii=False, allow_nan=False, indent=indent)


def check_record(record, kind="resume"):
    """Return a list of problems (empty list = record matches the schema)."""
    template = RESUME_TEMPLATE if kind == "resume" else JOB_TEMPLATE
    problems = []
    if set(record) != set(template):
        problems.append(f"keys mismatch: missing={set(template) - set(record)}, "
                        f"extra={set(record) - set(template)}")
    for key, default in template.items():
        if key in record and default is not None and not isinstance(record[key], type(default)):
            problems.append(f"'{key}' should be {type(default).__name__}, "
                            f"got {type(record[key]).__name__}")
    try:
        to_json(record)
    except ValueError as e:
        problems.append(f"not valid JSON: {e}")
    return problems


# ---------------------------------------------------------------------------
# Self-test: python schema.py
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    messy_resume = {
        "name": "  Priya Sharma ",
        "summary": float("nan"),                                  # NaN from pandas
        "skills": '["Python", "ml", null]',                        # JSON string from CSV
        "education": [{"degree": "B.Tech", "institution": "VIT", "year": None}],
        "experience": "Intern at ABC Corp, built ML models",       # plain string
        "projects": None,
        "city": "Pune",                                            # extra key -> dropped
    }
    messy_job = {
        "title": "Data Analyst",
        "required_skills": ["SQL", "", "Excel"],
        "required_experience": {"min_years": "2", "raw_text": "2+ years"},
        "description": "nan",
    }

    resume = build_resume(messy_resume)
    job = build_job(messy_job, job_id=12345)

    print(to_json(resume))
    print(to_json(job))
    print("Resume problems:", check_record(resume, "resume") or "none")
    print("Job problems:", check_record(job, "job") or "none")
