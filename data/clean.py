"""
clean.py — Builds resumes_clean.csv / resumes_clean.json in Sam's exact format:

    candidate_id, name, summary, skills, education, experience, projects, certifications

Key behaviour:
  - Every resume gets a candidate_id (CAND-000001, CAND-000002, ...).
  - Missing / broken fields never crash anything: they become "" or [].
  - The code decides where data goes: technologies/tools mentioned in experience
    and projects, and skills mentioned in summaries/responsibilities, are ALL
    added to "skills" (normalized, with the original text kept as "raw").
  - Output goes through schema.build_resume(), so labels are always exactly Sam's.
"""

import ast
import json
import re

import pandas as pd

from job_skills import extract_skills            # free-text skill finder (safe for "go", "r", ...)
from schema import RESUME_TEMPLATE, build_resume, is_missing, sequential_id, to_json
from skills_master import normalize_skill

INPUT_FILE = "resumes_raw.csv"
OUTPUT_CSV = "resumes_clean.csv"
OUTPUT_JSON = "resumes_clean.json"

JUNK_VALUES = {"unknown", "not specified", "n/a"}


# ---------------------------------------------------------------------------
# Small safe helpers — none of these ever raise
# ---------------------------------------------------------------------------
def _parse(cell):
    """CSV cell containing a Python repr -> Python object (or None)."""
    if is_missing(cell):
        return None
    if not isinstance(cell, str):
        return cell
    try:
        return ast.literal_eval(cell)
    except (ValueError, SyntaxError, MemoryError, RecursionError):
        return None


def _as_list(value):
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return list(value)
    return [value]


def _as_dict(value):
    return value if isinstance(value, dict) else {}


def _s(value):
    """Anything -> clean string ('' for missing / 'Unknown')."""
    if is_missing(value) or isinstance(value, (dict, list, tuple)):
        return ""
    text = re.sub(r"\s+", " ", str(value)).strip()
    return "" if text.lower() in JUNK_VALUES else text


def _first(d, *keys):
    """First non-empty string among several possible keys."""
    for key in keys:
        text = _s(d.get(key))
        if text:
            return text
    return ""


def _strings(value):
    """List of strings or of {'name': ...} dicts -> list of clean strings."""
    out = []
    for item in _as_list(value):
        text = _first(item, "name", "title") if isinstance(item, dict) else _s(item)
        if text:
            out.append(text)
    return out


def _year(text):
    match = re.search(r"(19|20)\d{2}", text or "")
    return match.group(0) if match else _s(text)


def _join(*parts, sep=", "):
    if sep.strip() == ".":                    # avoid "text.. next"
        parts = [p.rstrip(". ") if p else p for p in parts]
    return sep.join(p for p in parts if p)


# ---------------------------------------------------------------------------
# Section extractors — each returns (entries, skill_strings_found, free_text)
# ---------------------------------------------------------------------------
def extract_personal(cell):
    info = _as_dict(_parse(cell))
    return _s(info.get("name")), _s(info.get("summary"))


def extract_skill_section(cell):
    data = _as_dict(_parse(cell))
    names = []
    for items in _as_dict(data.get("technical")).values():
        names.extend(_strings(items))
    return names


def extract_experience(cell):
    entries, skills, texts = [], [], []
    for job in _as_list(_parse(cell)):
        job = _as_dict(job)
        if not job:
            continue
        title = _first(job, "title", "role", "position")
        company = _first(job, "company", "organization", "employer")
        dates = _as_dict(job.get("dates"))
        duration = _s(dates.get("duration")) or _join(_s(dates.get("start")), _s(dates.get("end")), sep=" - ")
        responsibilities = _strings(job.get("responsibilities"))
        description = " ".join(responsibilities) or _s(job.get("description"))

        env = _as_dict(job.get("technical_environment"))
        techs = (_strings(env.get("technologies")) + _strings(env.get("tools"))
                 + _strings(env.get("methodologies")))
        skills.extend(techs)
        texts.append(description)

        header = _join(title, company and f"at {company}", duration and f"({duration})", sep=" ")
        raw_text = _join(header, description, techs and "Technologies: " + ", ".join(techs), sep=". ")
        entries.append({"title": title, "company": company, "duration": duration,
                        "description": description, "raw_text": raw_text})
    return entries, skills, texts


def extract_education(cell):
    entries = []
    for edu in _as_list(_parse(cell)):
        edu = _as_dict(edu)
        if not edu:
            continue
        degree_info = edu.get("degree")
        if isinstance(degree_info, dict):
            degree = _first(degree_info, "level", "name", "type")
            field = _first(degree_info, "field", "major")
        else:
            degree, field = _s(degree_info), _first(edu, "field", "major")
        inst = edu.get("institution")
        institution = _first(inst, "name") if isinstance(inst, dict) else _s(inst)
        dates = _as_dict(edu.get("dates"))
        year = _year(_first(dates, "expected_graduation", "end", "graduation", "year")
                     or _first(edu, "year", "graduation_year"))

        raw_text = _join(_join(degree, field and f"in {field}", sep=" "), institution, sep=", ")
        raw_text = _join(raw_text, year and f"({year})", sep=" ")
        entries.append({"degree": degree, "field": field, "institution": institution,
                        "year": year, "raw_text": raw_text})
    return entries


def extract_projects(cell):
    entries, skills, texts = [], [], []
    for proj in _as_list(_parse(cell)):
        if isinstance(proj, str):
            proj = {"description": proj}
        proj = _as_dict(proj)
        if not proj:
            continue
        title = _first(proj, "name", "title")
        description = (_first(proj, "description", "summary")
                       or " ".join(_strings(proj.get("responsibilities") or proj.get("highlights"))))
        env = _as_dict(proj.get("technical_environment"))
        techs = (_strings(proj.get("technologies")) + _strings(proj.get("tools"))
                 + _strings(env.get("technologies")) + _strings(env.get("tools")))
        skills.extend(techs)
        texts.append(description)

        normalized_techs = []
        for t in techs:
            entry = normalize_skill(t)
            if entry and entry["normalized"] not in normalized_techs:
                normalized_techs.append(entry["normalized"])

        raw_text = _join(title, description, techs and "Technologies: " + ", ".join(techs), sep=". ")
        entries.append({"title": title, "description": description,
                        "technologies": normalized_techs, "raw_text": raw_text})
    return entries, skills, texts


def extract_certifications(cell):
    entries = []
    for cert in _as_list(_parse(cell)):
        if isinstance(cert, str):
            cert = {"name": cert}
        cert = _as_dict(cert)
        if not cert:
            continue
        name = _first(cert, "name", "title")
        issuer = _first(cert, "issuer", "organization", "provider")
        year = _year(_first(cert, "date", "year", "issued"))
        description = _s(cert.get("description"))
        raw_text = _join(_join(name, issuer and f"by {issuer}", year and f"({year})", sep=" "),
                         description, sep=". ")
        entries.append({"name": name, "issuer": issuer, "year": year, "raw_text": raw_text})
    return entries


# ---------------------------------------------------------------------------
# Skill routing: collect skills from EVERY section, normalize, de-duplicate
# ---------------------------------------------------------------------------
def merge_skills(listed, free_texts):
    merged, seen = [], set()

    def add(entry):
        if entry and entry["normalized"].lower() not in seen:
            seen.add(entry["normalized"].lower())
            merged.append(entry)

    for text in listed:                       # explicit skills / technologies first
        add(normalize_skill(text))
    for text in free_texts:                   # then skills mentioned in sentences
        for entry in extract_skills(text):
            add(entry)
    return merged


def build_row(row, number):
    name, summary = extract_personal(row.get("personal_info"))
    section_skills = extract_skill_section(row.get("skills"))
    experience, exp_skills, exp_texts = extract_experience(row.get("experience"))
    projects, proj_skills, proj_texts = extract_projects(row.get("projects"))

    record = {
        "name": name,
        "summary": summary,
        "skills": merge_skills(section_skills + exp_skills + proj_skills,
                               [summary] + exp_texts + proj_texts),
        "education": extract_education(row.get("education")),
        "experience": experience,
        "projects": projects,
        "certifications": extract_certifications(row.get("certifications")),
    }
    return build_resume(record, candidate_id=sequential_id("CAND", number))


def main():
    df = pd.read_csv(INPUT_FILE)
    print(f"Loaded {len(df)} raw resumes")

    before = len(df)
    df = df.drop_duplicates()
    print(f"Removed {before - len(df)} exact duplicates")

    resumes, skipped = [], 0
    for row in df.to_dict("records"):
        record = build_row(row, len(resumes) + 1)
        if not (record["skills"] or record["experience"] or record["education"]):
            skipped += 1                      # nothing usable to match on
            continue
        resumes.append(record)
    print(f"Skipped {skipped} resumes with no skills, experience or education")

    # CSV: one column per label, nested lists stored as JSON strings
    out = pd.DataFrame(resumes, columns=list(RESUME_TEMPLATE))
    for col in ["skills", "education", "experience", "projects", "certifications"]:
        out[col] = out[col].apply(lambda v: to_json(v, indent=None))
    out.to_csv(OUTPUT_CSV, index=False)

    # JSON: list of records, strict (no NaN possible)
    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(resumes, f, ensure_ascii=False, allow_nan=False)

    print(f"Saved {len(resumes)} resumes -> {OUTPUT_CSV}, {OUTPUT_JSON}")
    filled = {k: sum(1 for r in resumes if r[k]) for k in RESUME_TEMPLATE}
    print("Non-empty counts per label:", filled)
    print("\nSample resume:\n" + to_json(resumes[0])[:2500])


if __name__ == "__main__":
    main()