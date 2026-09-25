"""
parse_jd.py — Live job-description parser for recruiter uploads (rule-based, no LLM).

Output: EXACTLY the same format as jobs_final.json (schema.build_job):
    job_id, title, required_skills, preferred_skills, required_experience, education, description
plus one status key for the backend:
    "error": None on success, or a message string. On error all other labels are
    present but empty. The backend should check "error" and can drop that key
    before passing the job to matching.

Two entry points:
    parse_jd(pdf_path)   -> for uploaded PDF files
    parse_jd_text(text)  -> if the recruiter pastes the JD as text instead
"""

import json
import re

from build_jobs import extract_education, extract_experience, fix_glued, split_skills
from parse_resume import extract_text_from_pdf
from schema import build_job, to_json

_TITLE_LABEL = re.compile(
    r"^\s*(?:job\s+title|position(?:\s+title)?|role(?:\s+title)?|designation|title|opening)\s*[:\-–]\s*(.+)$",
    re.IGNORECASE)
_NOT_TITLE = re.compile(
    r"^(?:job description|jd|about|company|location|salary|ctc|experience|department|"
    r"job type|employment type|date|posted|overview|summary|responsibilities|requirements)\b",
    re.IGNORECASE)


def extract_title(text):
    lines = [l.strip(" \t•-*") for l in text.splitlines() if l.strip(" \t•-*")]
    for line in lines[:25]:                                  # 1) "Job Title: Data Analyst"
        match = _TITLE_LABEL.match(line)
        if match:
            return match.group(1).strip(" .|")[:120]
    for line in lines[:8]:                                   # 2) first short, title-like line
        clean = re.sub(r"^job description\s*[:\-–]?\s*", "", line, flags=re.IGNORECASE).strip()
        if (clean and len(clean.split()) <= 10 and not clean.endswith(".")
                and not _NOT_TITLE.match(clean) and not re.search(r"@|https?://|\d{5,}", clean)):
            return clean[:120]
    return ""


def _clean_description(text):
    text = fix_glued(text)
    text = re.sub(r"[ \t\u00a0\u2002-\u200b]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


def _error(message):
    result = build_job({}, job_id="")
    result["job_id"] = ""
    result["error"] = message
    return result


def parse_jd_text(text):
    if not isinstance(text, str) or not text.strip():
        return _error("Job description is empty.")
    try:
        description = _clean_description(text)
        required, preferred = split_skills(description)
        result = build_job({
            "title": extract_title(description),
            "required_skills": required,
            "preferred_skills": preferred,
            "required_experience": extract_experience(description),
            "education": extract_education(description),
            "description": description,
        })                                                    # job_id generated from content
    except Exception as e:                                    # never crash the backend
        return _error(f"Could not parse job description: {e}")
    result["error"] = None
    return result


def parse_jd(pdf_path):
    if not isinstance(pdf_path, str) or not pdf_path.lower().endswith(".pdf"):
        return _error(f"Unsupported file type. Only PDF files are supported (got: {pdf_path})")
    try:
        text = extract_text_from_pdf(pdf_path)
    except FileNotFoundError:
        return _error(f"File not found: {pdf_path}")
    except Exception as e:
        return _error(f"Could not read PDF file: {e}")
    if not text or not text.strip():
        return _error("PDF was read but contained no extractable text (may be a scanned image).")
    return parse_jd_text(text)


if __name__ == "__main__":
    test_files = ["sample_jd.pdf", "not_a_jd.docx", "missing_jd.pdf"]

    for path in test_files:
        print("=" * 60)
        print(f"PARSING: {path}")
        print("=" * 60)
        parsed = parse_jd(path)
        shown = dict(parsed, description=parsed["description"][:300] + ("..." if parsed["description"] else ""))
        print(to_json(shown))
        if parsed["error"] is None:
            output_name = path.replace(".pdf", "_parsed.json")
            with open(output_name, "w", encoding="utf-8") as f:
                json.dump(parsed, f, indent=2, ensure_ascii=False, allow_nan=False)
            print(f"\nSaved {output_name}")
        print()

    print("=" * 60)
    print("PARSING: pasted text example")
    print("=" * 60)
    example = """Job Title: Junior Data Analyst
Requirements:
- 1-2 years of experience with SQL and Power BI.
- Bachelor's degree in Statistics or a related field.
Good to have:
- Python
- Experience with Tableau"""
    shown = parse_jd_text(example)
    shown["description"] = shown["description"][:80] + "..."
    print(to_json(shown))
