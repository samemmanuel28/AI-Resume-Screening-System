"""
build_jobs.py — Turns the big jobs_clean.csv (122k rows, ~457MB, local only) into a
small file in Sam's exact job format that fits the 512MB backend:

    job_id, title, required_skills, preferred_skills, required_experience, education, description

Outputs: jobs_final.json and jobs_final.csv (small enough to commit to git).

How it decides where data goes:
  - skills under "Preferred / Nice to have / Bonus" headings, or in sentences saying
    "...is a plus", "preferred" -> preferred_skills; everything else -> required_skills
  - skills that only appear in "About us / Benefits / EEO" text are ignored
  - "3+ years of experience" -> required_experience.min_years = 3 (sentence kept as raw_text)
  - "Bachelor's degree in Computer Science" -> education entry
"""

import json
import os
import re

import pandas as pd

from job_skills import extract_skills
from schema import JOB_TEMPLATE, build_job, is_missing, to_json

INPUT_FILE = "jobs_clean.csv"
OUTPUT_JSON = "jobs_final.json"
OUTPUT_CSV = "jobs_final.csv"

# ---- Settings (change these if Sam needs more/fewer jobs) ----
MAX_JOBS = 5000            # how many jobs to keep
MIN_SKILLS = 3             # a job must mention at least this many real (non-soft) skills
MAX_DESC_CHARS = 3000      # description is cut at a sentence end near this length
RANDOM_SEED = 42           # same seed -> same sample every run

SOFT_SKILLS = {"Communication", "Leadership", "Problem Solving", "Customer Service",
               "Sales", "Marketing", "Budgeting", "Accounting"}

# ---------------------------------------------------------------------------
# Splitting a description into (section mode, sentence) pieces
# ---------------------------------------------------------------------------
_PREFERRED = re.compile(
    r"\b(preferred|nice[\s-]to[\s-]haves?|a plus|bonus|desired|desirable|good[\s-]to[\s-]have|"
    r"advantageous|ideally|beneficial|not required|would be great)\b", re.IGNORECASE)
_REQUIRED_HEAD = re.compile(
    r"\b(requirements?|required|qualifications?|must[\s-]haves?|what you(?:'ll| will) need|"
    r"what we(?:'re| are) looking for|minimum|basic|skills|you have|who you are|experience|"
    r"responsibilities|what you(?:'ll| will) do|duties|the role|about the role|role|job description)\b",
    re.IGNORECASE)
_OTHER_HEAD = re.compile(
    r"\b(about us|about the company|who we are|benefits|perks|compensation|salary|pay range|"
    r"equal opportunity|eeo|our company|why join|what we offer|company overview)\b", re.IGNORECASE)
# split after . ! ? only when a new sentence starts (so "B.E. in Computer Science" stays whole)
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9•(\"'])|\s*[•●▪]\s*")


# LinkedIn often lost the line breaks between bullets: "technical fieldAt least 4 years",
# "platforms.At least". Put the break back, but only before typical bullet-starting words
# so skills like "JavaScript" or "PyTorch" are never split.
_BULLET_STARTS = (r"At least|Minimum|Experience|Bachelor|Master|Proficien|Strong|Knowledge|"
                  r"Familiarity|Ability|Excellent|Preferred|Required|Must|Nice to|Bonus|"
                  r"Understanding|Demonstrated|Proven|Hands-on|Working|Solid|Expertise|Advanced|"
                  r"Degree|Responsibilities|Requirements|Qualifications|What you|You will|You have|"
                  r"Design|Develop|Build|Collaborate|Lead|Manage|Own|Partner|Work with")
_GLUED_RE = re.compile(rf"(?<=[a-z0-9)])(?=(?:{_BULLET_STARTS})\b)|(?<=[a-z]{{2}}[.!?])(?=[A-Z])")


def fix_glued(text):
    return _GLUED_RE.sub("\n", text)


def _is_heading(line):
    """
    'Preferred Qualifications:', 'Nice to have', 'REQUIREMENTS' are headings.
    'Experience with Docker' or 'Strong SQL skills' are bullets, not headings.
    """
    words = line.split()
    if len(words) > 8 or line.endswith("."):
        return False
    if line.endswith(":"):
        return True
    if len(words) > 5 or re.search(r"\b(with|in|of|using|on|for)\b", line, re.IGNORECASE):
        return False
    if extract_skills(line):                   # "Strong SQL skills" names a skill -> it's a bullet
        return False
    return any(p.search(line) for p in (_PREFERRED, _OTHER_HEAD, _REQUIRED_HEAD)) or line.isupper()


def _pieces(description):
    """Yield (mode, sentence). mode is 'required', 'preferred' or 'other'."""
    mode = "required"
    for line in re.split(r"[\r\n]+", fix_glued(description)):
        line = line.strip(" \t-*")
        if not line:
            continue
        if _is_heading(line):
            if _PREFERRED.search(line):
                mode = "preferred"
            elif _OTHER_HEAD.search(line):
                mode = "other"
            elif _REQUIRED_HEAD.search(line):
                mode = "required"
        for sentence in _SENTENCE_SPLIT.split(line):
            sentence = sentence.strip()
            if sentence:
                yield mode, sentence


# ---------------------------------------------------------------------------
# Skills: required vs preferred
# ---------------------------------------------------------------------------
def split_skills(description):
    required, preferred, other = [], [], []
    for mode, sentence in _pieces(description):
        if mode == "other":
            target = other
        elif mode == "preferred" or _PREFERRED.search(sentence):
            target = preferred
        else:
            target = required
        target.extend(extract_skills(sentence))

    def dedupe(items, exclude=()):
        seen, out = {s.lower() for s in exclude}, []
        for item in items:
            key = item["normalized"].lower()
            if key not in seen:
                seen.add(key)
                out.append(item)
        return out

    required = dedupe(required)
    if not required and not preferred:           # no clear sections -> use everything
        required = dedupe(other)
    preferred = dedupe(preferred, exclude=[s["normalized"] for s in required])
    return required, preferred


# ---------------------------------------------------------------------------
# Experience: "3+ years", "2-5 years", "five years" near the word "experience"
# ---------------------------------------------------------------------------
_WORD_NUMBERS = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6",
                 "seven": "7", "eight": "8", "nine": "9", "ten": "10", "twelve": "12", "fifteen": "15"}
_WORD_NUM_RE = re.compile(r"\b(" + "|".join(_WORD_NUMBERS) + r")\b", re.IGNORECASE)
_YEARS_RE = re.compile(
    r"(\d{1,2})(?:\.\d)?\s*\+?\s*(?:(?:-|–|to)\s*\d{1,2}\s*\+?\s*)?(?:years?|yrs?)\b", re.IGNORECASE)


def extract_experience(description, experience_level=""):
    found = []                                            # (is_preferred, years, sentence)
    for mode, sentence in _pieces(description):
        if "experience" not in sentence.lower():
            continue
        text = _WORD_NUM_RE.sub(lambda m: _WORD_NUMBERS[m.group(1).lower()], sentence)
        for match in _YEARS_RE.finditer(text):
            years = int(match.group(1))
            if 0 < years <= 15:
                is_pref = mode == "preferred" or bool(_PREFERRED.search(sentence))
                found.append((is_pref, years, sentence))
    if found:
        required_only = [f for f in found if not f[0]] or found
        # a candidate must meet ALL listed requirements -> the largest one is the minimum
        best = max(required_only, key=lambda f: f[1])
        return {"min_years": best[1], "raw_text": best[2][:300]}
    # no number in the text: keep LinkedIn's level as text, but don't invent a number
    return {"min_years": None, "raw_text": "" if is_missing(experience_level) else str(experience_level)}


# ---------------------------------------------------------------------------
# Education
# ---------------------------------------------------------------------------
_DEGREES = [
    ("PhD", r"\b(?:ph\.?\s?d\.?|doctorate|doctoral degree)"),
    ("MBA", r"\bmba\b"),
    ("Master's", r"\b(?:master['’]s|masters?(?=\s+(?:degree|of|in|program))|m\.s\.|m\.sc|msc|m\.tech|m\.e\.)"),
    ("Bachelor's", r"\b(?:bachelor(?:['’]?s)?\b|b\.s\.|bs degree|b\.a\.|ba degree|bsc|b\.sc|b\.tech|b\.e\.|"
                   r"undergraduate degree|4[\s-]year degree|four[\s-]year degree)"),
    ("Associate", r"\bassociate(?:['’]?s)? degree"),
    ("High School", r"\b(?:high school diploma|high school|ged)\b"),
]
_DEGREE_RES = [(name, re.compile(p, re.IGNORECASE)) for name, p in _DEGREES]
_FIELD_START = re.compile(r"\b(?:in|of)\s+", re.IGNORECASE)   # searched in the first ~25 characters
_FIELD_END = re.compile(
    r"\s+or\s+(?:an?\s+)?(?:equivalent|related|similar|technical|other|relevant)|[.;:(]|\d|"
    r"\s+(?:with|from|is|are|preferred|required|plus|and\s+\d)\b", re.IGNORECASE)


def _field_after(text):
    """'in Computer Science, Computer Engineering or a technical field' -> 'Computer Science, Computer Engineering'"""
    start = _FIELD_START.search(text[:25])            # "degree in", " / B.E. in", " of"
    if not start:
        return ""
    rest = text[start.end():]
    end = _FIELD_END.search(rest)
    field = (rest[:end.start()] if end else rest).strip(" ,-")
    if not field or len(field.split()) > 8 or field.lower() in {"a", "the", "experience", "any"}:
        return ""
    return field


def extract_education(description):
    entries, seen = [], set()
    for mode, sentence in _pieces(description):
        if mode == "other":
            continue
        for name, pattern in _DEGREE_RES:
            match = pattern.search(sentence)
            if not match or name in seen:
                continue
            seen.add(name)
            field = _field_after(sentence[match.end():])
            entries.append({"degree": name, "field": field, "raw_text": sentence[:300]})
    return entries


# ---------------------------------------------------------------------------
# Description trimming (keeps full sentences)
# ---------------------------------------------------------------------------
def trim_description(text):
    text = re.sub(r"[ \t]+", " ", fix_glued(text)).strip()
    if len(text) <= MAX_DESC_CHARS:
        return text
    cut = text[:MAX_DESC_CHARS]
    end = max(cut.rfind(". "), cut.rfind(".\n"), cut.rfind("\n"))
    return cut[:end + 1].strip() if end > MAX_DESC_CHARS // 2 else cut.strip()


# ---------------------------------------------------------------------------
def build_one(row):
    description = row["description"]
    required, preferred = split_skills(description)
    real_skills = [s for s in required + preferred if s["normalized"] not in SOFT_SKILLS]
    if len(real_skills) < MIN_SKILLS:
        return None
    return build_job({
        "title": row["title"],
        "required_skills": required,
        "preferred_skills": preferred,
        "required_experience": extract_experience(description, row.get("formatted_experience_level")),
        "education": extract_education(description),
        "description": trim_description(description),
    }, job_id=row["job_id"])


def main():
    cols = ["job_id", "title", "description", "formatted_experience_level"]
    df = pd.read_csv(INPUT_FILE, usecols=lambda c: c in cols, dtype={"job_id": str})
    print(f"Loaded {len(df)} jobs")

    df = df.dropna(subset=["job_id", "title", "description"])
    df = df.drop_duplicates(subset=["title", "description"])
    df = df.drop_duplicates(subset=["job_id"])
    print(f"After removing duplicates: {len(df)}")

    df = df.sample(frac=1, random_state=RANDOM_SEED)       # shuffle once, reproducibly
    jobs, checked = [], 0
    for row in df.to_dict("records"):
        checked += 1
        job = build_one(row)
        if job:
            jobs.append(job)
            if len(jobs) >= MAX_JOBS:
                break
        if checked % 2000 == 0:
            print(f"  checked {checked}, kept {len(jobs)}")
    print(f"Kept {len(jobs)} jobs out of {checked} checked (need >= {MIN_SKILLS} real skills)")

    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(jobs, f, ensure_ascii=False, allow_nan=False)

    out = pd.DataFrame(jobs, columns=list(JOB_TEMPLATE))
    for col in ["required_skills", "preferred_skills", "required_experience", "education"]:
        out[col] = out[col].apply(lambda v: to_json(v, indent=None))
    out.to_csv(OUTPUT_CSV, index=False)

    size_mb = os.path.getsize(OUTPUT_JSON) / 1_000_000
    print(f"Saved {OUTPUT_JSON} ({size_mb:.1f} MB) and {OUTPUT_CSV}")
    with_exp = sum(1 for j in jobs if j["required_experience"]["min_years"] is not None)
    with_pref = sum(1 for j in jobs if j["preferred_skills"])
    with_edu = sum(1 for j in jobs if j["education"])
    print(f"Jobs with min_years: {with_exp} | with preferred skills: {with_pref} | with education: {with_edu}")
    if jobs:
        sample = dict(jobs[0], description=jobs[0]["description"][:300] + "...")
        print("\nSample job:\n" + to_json(sample))


if __name__ == "__main__":
    main()
