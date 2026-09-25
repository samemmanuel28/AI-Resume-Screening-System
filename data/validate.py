"""
validate.py — Sanity checks on everything the team receives.

Checks resumes_clean.json, jobs_final.json and the sample files:
  - valid strict JSON (no NaN / Infinity anywhere)
  - every record has EXACTLY the predefined labels, with the right types
  - IDs present and unique
  - every skill has a non-empty "raw" and "normalized"
  - min_years is a number or null
  - how full each label is (so gaps are visible)
It also runs both live parsers on the sample PDFs if they exist.

Exit code 0 = all good, 1 = problems found (so run_pipeline.py can stop).
"""

import json
import os
import random
import sys

from schema import RESUME_TEMPLATE, JOB_TEMPLATE, check_record, to_json

problems = []


def _reject_nan(value):
    raise ValueError(f"invalid JSON constant: {value}")


def load_strict(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f, parse_constant=_reject_nan)


def check_skills(record, fields, label):
    for field in fields:
        for skill in record[field]:
            if not skill.get("raw") or not skill.get("normalized"):
                problems.append(f"{label}: empty skill entry in '{field}': {skill}")
                return


def validate_file(path, kind):
    if not os.path.exists(path):
        problems.append(f"{path} is missing")
        return
    print(f"\n=== {path} ===")
    try:
        records = load_strict(path)
    except ValueError as e:
        problems.append(f"{path}: not valid strict JSON ({e})")
        return
    if not isinstance(records, list) or not records:
        problems.append(f"{path}: expected a non-empty list of records")
        return

    template = RESUME_TEMPLATE if kind == "resume" else JOB_TEMPLATE
    id_key = "candidate_id" if kind == "resume" else "job_id"
    skill_fields = ["skills"] if kind == "resume" else ["required_skills", "preferred_skills"]

    bad = 0
    for i, record in enumerate(records):
        issues = check_record(record, kind)
        if issues:
            bad += 1
            if bad <= 3:
                problems.append(f"{path} record {i}: {issues}")
            continue
        check_skills(record, skill_fields, f"{path} record {i}")
        if kind == "job":
            years = record["required_experience"]["min_years"]
            if years is not None and not isinstance(years, (int, float)):
                problems.append(f"{path} record {i}: min_years is {years!r}")
    if bad > 3:
        problems.append(f"{path}: {bad} records with schema problems in total")

    ids = [r.get(id_key) for r in records]
    if any(not x for x in ids):
        problems.append(f"{path}: some records have an empty {id_key}")
    if len(set(ids)) != len(ids):
        problems.append(f"{path}: {len(ids) - len(set(ids))} duplicate {id_key}s")

    print(f"Records: {len(records)} | schema problems: {bad}")
    print("Filled in (non-empty) per label:")
    for key in template:
        if key == "required_experience":
            filled = sum(1 for r in records if r[key]["min_years"] is not None)
            print(f"  {key + '.min_years':28} {filled / len(records):6.1%}")
        else:
            filled = sum(1 for r in records if r.get(key))
            print(f"  {key:28} {filled / len(records):6.1%}")


def validate_parser(label, func, path, kind):
    if not os.path.exists(path):
        print(f"\n(skipping {label}: {path} not found)")
        return
    print(f"\n=== {label} on {path} ===")
    result = func(path)
    if result.get("error"):
        print(f"Returned an error (handled cleanly, no crash): {result['error']}")
        return
    record = {k: v for k, v in result.items() if k != "error"}
    issues = check_record(record, kind)
    if issues:
        problems.append(f"{label}: {issues}")
    else:
        print("Output matches the schema")


def main():
    validate_file("resumes_clean.json", "resume")
    validate_file("jobs_final.json", "job")
    validate_file("sample_resumes.json", "resume")
    validate_file("sample_jobs.json", "job")

    from parse_jd import parse_jd
    from parse_resume import parse_resume
    validate_parser("parse_resume", parse_resume, "sample_resume.pdf", "resume")
    validate_parser("parse_jd", parse_jd, "sample_jd.pdf", "job")

    print("\n" + "=" * 60)
    if problems:
        print(f"VALIDATION FAILED - {len(problems)} problem(s):")
        for p in problems:
            print("  -", p)
        sys.exit(1)
    print("VALIDATION PASSED - all files match the schema")


if __name__ == "__main__":
    main()
