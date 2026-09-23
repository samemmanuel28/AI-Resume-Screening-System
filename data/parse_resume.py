import re
import json
import pdfplumber
from skills_master import MASTER_SKILLS, SKILL_ALIASES, AMBIGUOUS_BARE_NAMES


def extract_text_from_pdf(pdf_path):
    text = ""
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                text += page_text + "\n"
    return text


SECTION_HEADERS = [
    "profile", "summary", "objective",
    "education", "academic background",
    "skills", "technical skills", "core competencies",
    "languages",
    "experience", "professional experience", "work experience", "employment history",
    "projects", "personal projects",
    "certifications", "certificates", "licenses",
    "achievements", "awards", "honors",
    "publications",
    "extracurricular", "activities", "volunteering",
]


def split_into_sections(text):
    lines = text.split("\n")
    sections = {}
    current_header = "header"
    sections[current_header] = []

    for line in lines:
        stripped = line.strip()
        lower = stripped.lower()

        matched_header = None
        for header in SECTION_HEADERS:
            if lower == header or lower.startswith(header):
                if len(stripped) < 40:
                    matched_header = header
                    break

        if matched_header:
            current_header = matched_header
            sections[current_header] = []
        else:
            sections[current_header].append(stripped)

    return {k: "\n".join(v).strip() for k, v in sections.items() if v}


# ---- Skill extraction ----
search_terms = {}
for alias, canonical in SKILL_ALIASES.items():
    search_terms[alias.lower()] = canonical
for skill in MASTER_SKILLS:
    if skill not in AMBIGUOUS_BARE_NAMES:
        search_terms[skill.lower()] = skill

terms_sorted = sorted(search_terms.keys(), key=len, reverse=True)
combined_pattern = re.compile(
    r'(?<![a-zA-Z0-9])(' + '|'.join(re.escape(t) for t in terms_sorted) + r')(?![a-zA-Z0-9])'
)


def extract_skills_from_full_text(text):
    text_lower = text.lower()
    matches = combined_pattern.findall(text_lower)
    found = {search_terms[m] for m in matches}
    return sorted(found)


SHORT_SKILLS = {"c": "C", "r": "R", "go": "Go"}


def extract_short_skills_from_skills_section(skills_section_text):
    found = set()
    if not skills_section_text:
        return found

    tokens = re.split(r'[\n,•|;]+', skills_section_text)
    for token in tokens:
        for word in token.split():
            cleaned = word.strip().strip(".,;:").lower()
            if cleaned in SHORT_SKILLS:
                found.add(SHORT_SKILLS[cleaned])
    return found


# ---- Education extraction ----
DEGREE_PATTERNS = [
    r'\bB\.?\s?Tech\b', r'\bM\.?\s?Tech\b',
    r'\bB\.?\s?E\.?\b', r'\bM\.?\s?E\.?\b',
    r'\bB\.?\s?Sc\.?\b', r'\bM\.?\s?Sc\.?\b',
    r'\bB\.?\s?A\.?\b', r'\bM\.?\s?A\.?\b',
    r'\bB\.?\s?Com\.?\b', r'\bM\.?\s?Com\.?\b',
    r'\bBachelor(?:\'?s)?(?:\s+of\s+\w+)?\b',
    r'\bMaster(?:\'?s)?(?:\s+of\s+\w+)?\b',
    r'\bPh\.?\s?D\.?\b', r'\bMBA\b', r'\bDiploma\b',
    r'\bSecondary Education\b', r'\bSenior Secondary\b',
    r'\bPre-?University\b', r'\bPUC\b', r'\bPlus Two\b',
    r'\bICSE\b', r'\bCBSE\b', r'\b(?:Std|Standard|Class)\.?\s?[XVI0-9]+\b',
    r'\bMatriculation\b', r'\bExamination\b', r'\bBoard\b',
]

INSTITUTION_KEYWORDS = ["university", "college", "institute", "academy"]

# Matches a leading "City, Country " prefix that often sits before an
# institution name on the same resume line (e.g. "Bengaluru, India Presidency University")
# Only strips the prefix - never touches the rest of the line.
LOCATION_PREFIX_PATTERN = re.compile(
    r'^([A-Za-z][A-Za-z.\-]*(?:\s[A-Za-z][A-Za-z.\-]*)*),\s*([A-Za-z][A-Za-z.\-]*)\s+'
)


def clean_institution_name(raw_line):
    match = LOCATION_PREFIX_PATTERN.match(raw_line)
    if match:
        remainder = raw_line[match.end():].strip()
        if remainder:
            return remainder
    return raw_line.strip()


def extract_education_entries(education_text):
    if not education_text:
        return []

    entries = []
    lines = [l.strip() for l in education_text.split("\n") if l.strip()]

    current_entry = {"degree": None, "field": None, "institution": None}

    for line in lines:
        degree_match = None
        for pattern in DEGREE_PATTERNS:
            m = re.search(pattern, line, re.IGNORECASE)
            if m:
                degree_match = m.group()
                break

        institution_match = None
        for keyword in INSTITUTION_KEYWORDS:
            if keyword in line.lower():
                institution_match = line
                break

        if not institution_match and "high school" in line.lower():
            institution_match = line

        if degree_match:
            if current_entry["degree"] or current_entry["institution"]:
                entries.append(current_entry)
            current_entry = {"degree": degree_match.strip(), "field": None, "institution": None}

            after_degree = line[line.find(degree_match) + len(degree_match):].strip()
            after_degree = after_degree.lstrip(".,-:() ")
            if after_degree:
                current_entry["field"] = after_degree

        elif institution_match and current_entry["degree"] and not current_entry["institution"]:
            current_entry["institution"] = clean_institution_name(institution_match)

    if current_entry["degree"] or current_entry["institution"]:
        entries.append(current_entry)

    return entries


# ---- Experience extraction ----
DATE_RANGE_PATTERN = re.compile(
    r'(\d{1,2}/\d{4}|\b\d{4}\b)\s*[-–—to]+\s*(\d{1,2}/\d{4}|\b\d{4}\b|present|current)',
    re.IGNORECASE
)


def extract_experience_entries(experience_text):
    if not experience_text:
        return []

    entries = []
    lines = [l.strip() for l in experience_text.split("\n") if l.strip()]

    current_entry = None

    for line in lines:
        date_match = DATE_RANGE_PATTERN.search(line)

        if date_match:
            if current_entry:
                entries.append(current_entry)
            current_entry = {
                "dates": date_match.group().strip(),
                "role": None,
                "company": None,
                "description": ""
            }
            remaining = line[:date_match.start()] + line[date_match.end():]
            remaining = remaining.strip(" -–—")
            if remaining:
                current_entry["role"] = remaining
        elif current_entry is not None:
            if current_entry["role"] is None:
                current_entry["role"] = line
            elif current_entry["company"] is None:
                current_entry["company"] = line
            else:
                current_entry["description"] += " " + line

    if current_entry:
        entries.append(current_entry)

    for e in entries:
        e["description"] = e["description"].strip()

    return entries


# ---- Main entry point ----
def parse_resume(pdf_path):
    if not pdf_path.lower().endswith(".pdf"):
        return {
            "error": f"Unsupported file type. Only PDF files are supported (got: {pdf_path})",
            "summary": "",
            "skills": [],
            "education": [],
            "experience": [],
            "other_sections": {},
        }

    try:
        raw_text = extract_text_from_pdf(pdf_path)
    except Exception as e:
        return {
            "error": f"Could not read PDF file: {str(e)}",
            "summary": "",
            "skills": [],
            "education": [],
            "experience": [],
            "other_sections": {},
        }

    if not raw_text or not raw_text.strip():
        return {
            "error": "PDF was read but contained no extractable text (may be a scanned image).",
            "summary": "",
            "skills": [],
            "education": [],
            "experience": [],
            "other_sections": {},
        }

    sections = split_into_sections(raw_text)

    all_skills = set(extract_skills_from_full_text(raw_text))
    skills_section_text = sections.get("skills", "") + " " + sections.get("technical skills", "")
    short_skills = extract_short_skills_from_skills_section(skills_section_text)
    all_skills.update(short_skills)

    education_entries = extract_education_entries(sections.get("education", ""))

    exp_text = sections.get("professional experience", "") or sections.get("experience", "") or sections.get("work experience", "")
    experience_entries = extract_experience_entries(exp_text)

    known = {"header", "profile", "summary", "objective", "education",
             "skills", "technical skills", "professional experience",
             "experience", "work experience"}
    other_sections = {k: v for k, v in sections.items() if k not in known}

    result = {
        "error": None,
        "summary": sections.get("profile", "") or sections.get("summary", "") or sections.get("objective", ""),
        "skills": sorted(all_skills),
        "education": education_entries,
        "experience": experience_entries,
        "other_sections": other_sections,
    }
    return result


if __name__ == "__main__":
    test_files = ["sample_resume.pdf", "sample_resume_2.pdf"]

    for path in test_files:
        print("=" * 60)
        print(f"PARSING: {path}")
        print("=" * 60)

        parsed = parse_resume(path)
        print(json.dumps(parsed, indent=2, ensure_ascii=False))

        output_name = path.replace(".pdf", "_parsed.json")
        with open(output_name, "w", encoding="utf-8") as f:
            json.dump(parsed, f, indent=2, ensure_ascii=False)
        print(f"\nSaved {output_name}")
        print()