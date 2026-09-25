
"""
parse_resume.py — Live single-resume PDF parser (rule-based, no LLM).
 
Output: EXACTLY the same format as resumes_clean.json (schema.build_resume):
    candidate_id, name, summary, skills, education, experience, projects, certifications
plus one status key for the backend:
    "error": None on success, or a message string. On error all other labels are
    present but empty, so nothing downstream crashes. The backend should check
    "error" and can drop that key before passing the resume to matching.
 
The code decides where content goes:
  - section headers are mapped by meaning ("Internships" -> experience,
    "Academic Projects" -> projects, "Profile"/"Objective" -> summary ...)
  - skills are collected from the skills section AND from anywhere else in the
    resume (experience, projects, summary...), normalized, original text kept.
"""
 
import json
import re
 
import pdfplumber
 
from job_skills import extract_skills
from schema import RESUME_TEMPLATE, build_resume, to_json
from skills_master import canonical_skill, normalize_skill, normalize_skill_list
 
 
def extract_text_from_pdf(pdf_path):
    text = ""
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                text += page_text + "\n"
    return re.sub(r"\(cid:\d+\)", "•", text)          # pdfplumber writes unknown bullets as (cid:N)
 
 
# ---------------------------------------------------------------------------
# Section detection: header synonym -> one of our labels
# ---------------------------------------------------------------------------
SECTION_MAP = {
    "summary": "summary", "professional summary": "summary", "profile": "summary",
    "career objective": "summary", "objective": "summary", "about me": "summary",
    "career summary": "summary",
 
    "skills": "skills", "technical skills": "skills", "key skills": "skills",
    "core competencies": "skills", "technologies": "skills", "tech stack": "skills",
    "tools": "skills", "technical proficiency": "skills", "areas of expertise": "skills",
 
    "education": "education", "academic background": "education",
    "academic qualifications": "education", "qualifications": "education",
    "educational qualifications": "education",
 
    "experience": "experience", "work experience": "experience",
    "professional experience": "experience", "employment history": "experience",
    "work history": "experience", "internships": "experience", "internship": "experience",
    "internship experience": "experience",
 
    "projects": "projects", "personal projects": "projects", "academic projects": "projects",
    "key projects": "projects", "project": "projects", "project experience": "projects",
 
    "certifications": "certifications", "certificates": "certifications",
    "certification": "certifications", "licenses": "certifications",
    "courses": "certifications", "licenses and certifications": "certifications",
 
    # recognised so they END the previous section, but not one of Sam's labels
    "languages": "other", "achievements": "other", "awards": "other", "honors": "other",
    "publications": "other", "extracurricular": "other", "extracurricular activities": "other",
    "activities": "other", "volunteering": "other", "hobbies": "other", "interests": "other",
    "declaration": "other", "references": "other", "personal details": "other",
    "contact": "other", "positions of responsibility": "other",
}
_HEADERS_LONGEST_FIRST = sorted(SECTION_MAP, key=len, reverse=True)
 
 
def detect_header(line):
    """Return our label if the line is a section header, else None."""
    text = line.strip().strip(":").strip()
    if not text or len(text.split()) > 5:
        return None
    low = re.sub(r"[^a-z&/ ]", "", text.lower()).strip()
    low = re.sub(r"\s+", " ", low)
    for header in _HEADERS_LONGEST_FIRST:
        if low == header or re.fullmatch(rf"{header}\s*(&|and|/)\s*[a-z ]+", low):
            return SECTION_MAP[header]
    return None
 
 
def split_into_sections(text):
    sections = {"header": []}
    current = "header"
    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped:
            continue
        label = detect_header(stripped)
        if label:
            current = label
            sections.setdefault(current, [])
        else:
            sections[current].append(stripped)
    return {k: v for k, v in sections.items() if v}      # label -> list of lines
 
 
# ---------------------------------------------------------------------------
# Name
# ---------------------------------------------------------------------------
_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z.'\-]*(?:\s+[A-Za-z][A-Za-z.'\-]*){1,3}$")
_NOT_NAME_WORDS = {"resume", "curriculum", "vitae", "cv", "profile", "contact"}
 
 
def extract_name(header_lines):
    for line in header_lines[:5]:
        candidate = re.split(r"[|•,@\t]| {3,}", line)[0].strip()
        words = {w.lower().strip(".") for w in candidate.split()}
        if _NAME_RE.match(candidate) and not words & _NOT_NAME_WORDS:
            return candidate.title() if candidate.isupper() else candidate
    return ""
 
 
# ---------------------------------------------------------------------------
# Skills
# ---------------------------------------------------------------------------
_BULLETS = "•●▪◦‣*-–·>°"
 
 
def _strip_bullet(line):
    return line.lstrip(_BULLETS + " \t").strip()
 
 
def _tidy(text):
    """Trim separators but keep brackets balanced: '(Data Science' -> '(Data Science)'."""
    text = re.sub(r"\(\s*\)", " ", text or "")              # empty "()" left after removing a year
    text = re.sub(r"\s+", " ", text).strip(" ,-–—|:;")
    text = re.sub(r"\(\s+", "(", text)
    text = re.sub(r"\s+\)", ")", text)
    if text.count("(") > text.count(")"):
        text += ")"
    elif text.count(")") > text.count("("):
        text = text[::-1].replace(")", "", 1)[::-1].strip()          # remove last unmatched ")"
    if text.startswith("(") and text.endswith(")") and text.count("(") == 1:
        text = text[1:-1].strip()                        # "(ICSE Std. X)" -> "ICSE Std. X"
    return text
 
 
_COUNTRIES = r"(?:India|USA|U\.S\.A|United States|UK|United Kingdom|Canada|Australia|Germany|Singapore|UAE)"
_LOCATION_RE = re.compile(rf"\b(?:[A-Z][a-z.\-]+\s)?[A-Z][a-z.\-]+,\s*{_COUNTRIES}\b")   # "New Delhi, India"
_GRADE_RE = re.compile(r"\d+(?:\.\d+)?\s*/\s*10\s*(?:CGPA|GPA)?|(?:CGPA|GPA|SGPA)\s*[:\-]?\s*\d+(?:\.\d+)?"
                       r"|\d+(?:\.\d+)?\s*%", re.IGNORECASE)
 
 
def _remove_location(text):
    return re.sub(r"\s+", " ", _LOCATION_RE.sub(" ", text)).strip(" ,-–|")
 
 
def _split_glued(part):
    """
    Column layouts glue items together: 'C++ Java', 'Microsoft Excel Power BI',
    'Problem-solving & analytical thinking Python'.
    Known skills are split out (longest match first); unknown words in between are
    kept together as one item. If no known skill is inside, the phrase is kept whole.
    """
    if canonical_skill(part) or len(part.split()) < 2:
        return [part]
    words, pieces, buffer, found_known, i = part.split(), [], [], False, 0
    while i < len(words):
        for size in range(min(4, len(words) - i), 0, -1):
            chunk = " ".join(words[i:i + size])
            if canonical_skill(chunk):
                if buffer:
                    pieces.append(" ".join(buffer))
                    buffer = []
                pieces.append(chunk)
                found_known = True
                i += size
                break
        else:
            buffer.append(words[i])
            i += 1
    if buffer:
        pieces.append(" ".join(buffer))
    if not found_known:
        return [part]
    pieces = [_tidy(p.strip("&")) for p in pieces]
    return [p for p in pieces if p and p.lower() not in {"and", "&"}]
 
 
def skills_from_skills_section(lines):
    """'Languages: Python, C, Java' -> ['Python', 'C', 'Java'] (label dropped)."""
    items = []
    for line in lines:
        line = _strip_bullet(line)
        if ":" in line:
            line = line.split(":", 1)[1]
        for part in re.split(r"[,|;•]| {2,}", line):
            part = part.strip(" .")
            if part and len(part.split()) <= 6:          # skip sentences
                items.extend(_split_glued(part))
    return items
 
 
def merge_skills(listed_items, full_text):
    merged, seen = [], set()
 
    def add(entry):
        if entry and entry["normalized"].lower() not in seen:
            seen.add(entry["normalized"].lower())
            merged.append(entry)
 
    for entry in normalize_skill_list(listed_items):   # skills section (C, R, Go OK here)
        add(entry)
    for entry in extract_skills(full_text):            # everywhere else (safe words only)
        add(entry)
    return merged
 
 
_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s*"
_DATE = rf"(?:{_MONTH})?(?:\d{{1,2}}/\d{{4}}|\b\d{{4}}\b)"
DATE_RANGE_PATTERN = re.compile(
    rf"{_DATE}\s*(?:-|–|—|to)\s*(?:{_DATE}|present|current|now|till date)",
    re.IGNORECASE,
)
 
 
# ---------------------------------------------------------------------------
# Education (original logic + year + raw_text)
# ---------------------------------------------------------------------------
DEGREE_PATTERNS = [
    r'\bB\.?\s?Tech\b', r'\bM\.?\s?Tech\b',
    r'\bB\.?\s?E\.?\b', r'\bM\.?\s?E\.?\b',
    r'\bB\.?\s?Sc\.?\b', r'\bM\.?\s?Sc\.?\b',
    r'\bB\.?\s?A\.?\b', r'\bM\.?\s?A\.?\b',
    r'\bB\.?\s?Com\.?\b', r'\bM\.?\s?Com\.?\b',
    r'\bBCA\b', r'\bMCA\b',
    r'\bBachelor(?:\'?s)?(?:\s+of\s+\w+)?\b',
    r'\bMaster(?:\'?s)?(?:\s+of\s+\w+)?\b',
    r'\bPh\.?\s?D\.?\b', r'\bMBA\b', r'\bDiploma\b',
    r'\bSecondary Education\b', r'\bSenior Secondary\b',
    r'\bPre[-\s]?University\b', r'\bPUC\b', r'\bPlus Two\b', r'\bHigher Secondary\b',
    r'\b(?:Std|Standard|Class)\.?\s?[XVI0-9]+\b', r'\bICSE\b', r'\bCBSE\b',
    r'\bMatriculation\b',
]
INSTITUTION_KEYWORDS = ["university", "college", "institute", "academy", "school"]
_INSTITUTION_RE = re.compile(
    r"(?:University|Institute|College) of [A-Z][\w]*(?:\s+(?:and\s+)?[A-Z][\w]*){0,3}|"   # "University of Mumbai"
    r"(?:[A-Z][\w.'&\-]*\s+)(?:(?:of|and|&|for|[A-Z][\w.'&\-]*)\s+){0,6}?"
    r"(?:University|College|Institute|Academy|School)(?:\s+(?:College|School|University))?"
    r"(?:\s+of\s+[A-Z][\w]*(?:\s+(?:and\s+)?[A-Z][\w]*){0,3})?"
)
_NOT_INSTITUTION = ("board", "examination", "council")
LOCATION_PREFIX_PATTERN = re.compile(
    r'^([A-Za-z][A-Za-z.\-]*(?:\s[A-Za-z][A-Za-z.\-]*)*),\s*([A-Za-z][A-Za-z.\-]*)\s+'
)
_YEAR_RE = re.compile(r"\b(19|20)\d{2}\b")
 
 
def clean_institution_name(raw_line):
    line = DATE_RANGE_PATTERN.sub(" ", raw_line)
    line = _GRADE_RE.sub(" ", line)
    line = _YEAR_RE.sub(" ", line)
    line = re.sub(r"(?<=[a-z])\d+", " ", line)          # 'School88' -> 'School'
    # "Karnataka School Examination and Assessment Board St Claret ..." -> drop the board part
    line = re.sub(r"^.*\b(?:Board|Council)\b", " ", line, flags=re.IGNORECASE)
    line = _remove_location(line)
    candidates = [m.group(0).strip() for m in _INSTITUTION_RE.finditer(line)]
    candidates = [c for c in candidates if not any(w in c.lower() for w in _NOT_INSTITUTION)]
    if candidates:
        # prefer university/college/institute over school, then the longest
        rank = lambda c: (not re.search(r"University|College|Institute", c), -len(c))
        return sorted(candidates, key=rank)[0]
    return _tidy(line)
 
 
def _new_edu(degree=""):
    return {"degree": degree, "field": "", "institution": "", "year": "", "lines": []}
 
 
def extract_education_entries(lines):
    entries, current = [], _new_edu()
 
    for line in lines:
        degree_match = None
        for pattern in DEGREE_PATTERNS:
            m = re.search(pattern, line, re.IGNORECASE)
            if m:
                degree_match = m.group()
                break
        is_institution = bool(_INSTITUTION_RE.search(line)) or any(
            k in line.lower() for k in INSTITUTION_KEYWORDS)
 
        is_board_line = bool(re.search(r"\b(?:Board|Council|Examination)\b", line, re.IGNORECASE))
        if is_board_line and not degree_match:
            # "2023 Karnataka ... Examination Board" = header of the NEXT qualification
            if current["degree"] or current["institution"]:
                entries.append(current)
                current = _new_edu()
        if degree_match:
            if current["degree"] or current["institution"]:
                entries.append(current)
                current = _new_edu()
            current["degree"] = degree_match.strip()
            after = line[line.find(degree_match) + len(degree_match):].strip().lstrip(".,-: ")
            after = _GRADE_RE.sub(" ", _YEAR_RE.sub(" ", after))
            after = re.sub(r"^\W*(?:in|of)\s+", "", after, flags=re.IGNORECASE)
            after = _remove_location(after)
            inst = _INSTITUTION_RE.search(after)
            if inst:                                          # field ends where institution starts
                after = after[:inst.start()]
            after = _tidy(after)
            if after and len(after.split()) <= 8 and after.lower() not in INSTITUTION_KEYWORDS:
                current["field"] = after
        if is_institution and not current["institution"]:
            name = clean_institution_name(line)
            if name and not any(w in name.lower() for w in _NOT_INSTITUTION):
                current["institution"] = name
        years = re.findall(r"\b(?:19|20)\d{2}\b", line)
        if years and not current["year"]:
            current["year"] = years[-1]
        current["lines"].append(line)
 
    if current["degree"] or current["institution"]:
        entries.append(current)
    for e in entries:
        e["raw_text"] = " ".join(e.pop("lines"))
    return entries
 
 
# ---------------------------------------------------------------------------
# Experience (original date-based logic + month names)
# ---------------------------------------------------------------------------
def extract_experience_entries(lines):
    entries, current = [], None
 
    for line in lines:
        date_match = DATE_RANGE_PATTERN.search(line)
        if date_match:
            if current:
                entries.append(current)
            current = {"title": "", "company": "", "duration": date_match.group().strip(),
                       "description": "", "lines": [line]}
            remaining = (line[:date_match.start()] + line[date_match.end():]).strip(" -–—|,()")
            if remaining:
                current["title"] = remaining
            continue
        if current is None:                       # text before the first dated line
            current = {"title": "", "company": "", "duration": "", "description": "", "lines": []}
        current["lines"].append(line)
        clean = _strip_bullet(line)
        if not current["title"] and line == clean:
            current["title"] = clean
        elif not current["company"] and line == clean and len(clean.split()) <= 8:
            current["company"] = clean
        else:
            current["description"] = (current["description"] + " " + clean).strip()
 
    if current:
        entries.append(current)
    for e in entries:
        e["raw_text"] = " ".join(e.pop("lines"))
        e["title"] = _tidy(_remove_location(e["title"]))
        e["company"] = _tidy(_remove_location(e["company"]))
    return entries
 
 
# ---------------------------------------------------------------------------
# Projects: a short non-bullet line starts a new project; the rest is description
# ---------------------------------------------------------------------------
_TECH_LINE = re.compile(r"^(?:tech(?:nologies)?(?:\s*stack)?|tools|built with|stack)\s*[:\-]\s*(.+)$",
                        re.IGNORECASE)
 
 
_ACTION_VERBS = {"developed", "built", "designed", "created", "implemented", "used", "worked",
                 "led", "managed", "deployed", "integrated", "trained", "analyzed", "analysed",
                 "wrote", "made", "achieved", "improved", "utilized", "utilised", "applied"}
_NON_TECH = {"Communication", "Leadership", "Problem Solving", "Customer Service", "Sales",
             "Marketing", "Budgeting", "Accounting", "Project Management", "Product Management"}
 
 
def _is_project_title(line, prev_line):
    clean = _strip_bullet(line)
    if line != clean or not clean:                        # bullet -> description
        return False
    first = clean.split()[0].lower().strip(".,:")
    if (not (clean[0].isupper() or clean[0].isdigit())    # lowercase = wrapped line
            or re.match(r"^\d+[.)]\s", clean)             # "1. Stock upload" = list item
            or len(clean.split()) > 10
            or clean.endswith((":", ","))
            or first in _ACTION_VERBS
            or _TECH_LINE.match(clean)):
        return False
    if clean.endswith("."):                               # "Gold price prediction." only if
        return prev_line is None or prev_line.rstrip().endswith(".")   # previous text finished
    return prev_line is None or not prev_line.rstrip().endswith((",", "-", "and", "the", "of"))
 
 
def extract_project_entries(lines):
    entries, current, prev = [], None, None
    for line in lines:
        is_title = _is_project_title(line, prev)
        prev = line
        if is_title or current is None:
            if current:
                entries.append(current)
            current = {"title": "", "description": "", "tech_items": [], "lines": []}
            if is_title:
                current["title"] = _tidy(_strip_bullet(line).rstrip("."))
                current["lines"].append(line)
                continue
        current["lines"].append(line)
        clean = _strip_bullet(line)
        tech = _TECH_LINE.match(clean)
        if tech:
            current["tech_items"].extend(p.strip() for p in re.split(r"[,|;/]", tech.group(1)))
        else:
            current["description"] = (current["description"] + " " + clean).strip()
    if current:
        entries.append(current)
 
    result = []
    for e in entries:
        raw_text = " ".join(e["lines"])
        techs = []
        for entry in normalize_skill_list(e["tech_items"]) + extract_skills(raw_text):
            if entry["normalized"] not in techs and entry["normalized"] not in _NON_TECH:
                techs.append(entry["normalized"])
        result.append({"title": e["title"], "description": e["description"],
                       "technologies": techs, "raw_text": raw_text})
    return result
 
 
# ---------------------------------------------------------------------------
# Certifications: one line = one certification
# ---------------------------------------------------------------------------
_PROVIDERS = ["NPTEL", "Coursera", "Udemy", "edX", "Hacker ?Rank", "Hacker Script", "Scaler",
              "Simplilearn", "Great Learning", "Infosys Springboard", "LinkedIn Learning",
              "Google", "Microsoft", "AWS", "Amazon Web Services", "IBM", "Cisco", "Oracle",
              "Meta", "freeCodeCamp", "Kaggle", "DataCamp", "Salesforce", "Red Hat", "CompTIA"]
_PROVIDER_RE = re.compile(r"^(?:" + "|".join(_PROVIDERS) + r")$", re.IGNORECASE)
# a provider name followed by a dash in the MIDDLE of a line = a second certification
_SECOND_CERT_RE = re.compile(r"\s+(?=(?:" + "|".join(_PROVIDERS) + r")\s*[-–:])", re.IGNORECASE)
 
 
def _one_certification(text):
    years = re.findall(r"\b(?:19|20)\d{2}\b", text)
    body = _tidy(_YEAR_RE.sub(" ", text))
    name, issuer = body, ""
    for sep in [" by ", " from ", " offered by "]:
        if sep in body:
            name, issuer = body.split(sep, 1)
            break
    else:
        for sep in [" - ", " – ", " | ", ": "]:
            if sep in body:
                left, right = (p.strip() for p in body.split(sep, 1))
                # "NPTEL - Deep Learning" vs "ML Specialization - Coursera":
                # the known provider (or else the shorter side) is the issuer
                if _PROVIDER_RE.match(left) or (not _PROVIDER_RE.match(right)
                                                and len(left.split()) < len(right.split())):
                    issuer, name = left, right
                else:
                    name, issuer = left, right
                break
    return {"name": _tidy(name), "issuer": _tidy(issuer),
            "year": years[-1] if years else "", "raw_text": text}
 
 
def extract_certification_entries(lines):
    entries, prev_line_start = [], None
    for line in lines:
        clean = _strip_bullet(line)
        if not clean:
            continue
        is_fragment = (clean[0].islower() or
                       (len(clean.split()) <= 2 and not re.search(r"[-–|:]", clean)
                        and not _PROVIDER_RE.match(clean)))
        if entries and is_fragment:                        # wrapped text from the line above
            target = entries[prev_line_start]              # left column wraps first
            entries[prev_line_start] = _one_certification(target["raw_text"] + " " + clean)
            continue
        prev_line_start = len(entries)
        for part in _SECOND_CERT_RE.split(clean):          # two columns -> two certifications
            if part.strip():
                entries.append(_one_certification(part.strip()))
    return entries
 
 
# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------
def _error(message):
    result = build_resume({}, candidate_id="")          # every label present, all empty
    result["candidate_id"] = ""
    result["error"] = message
    return result
 
 
def clean_extracted_text(text):
    """pdfplumber writes unknown bullet symbols as (cid:N) - turn them into real bullets."""
    return re.sub(r"\(cid:\d+\)", "•", text or "")


def parse_resume_text(raw_text):
    """
    Resume TEXT (already extracted from the PDF, e.g. by the backend) -> cleaned record.
    Same output as parse_resume(): all labels + "error" (None on success).
    """
    if not isinstance(raw_text, str) or not raw_text.strip():
        return _error("Resume text is empty (the PDF may be a scanned image).")

    raw_text = clean_extracted_text(raw_text)
    try:
        sections = split_into_sections(raw_text)
        get = lambda label: sections.get(label, [])

        record = {
            "name": extract_name(get("header")),
            "summary": " ".join(_strip_bullet(l) for l in get("summary")),
            "skills": merge_skills(skills_from_skills_section(get("skills")), raw_text),
            "education": extract_education_entries(get("education")),
            "experience": extract_experience_entries(get("experience")),
            "projects": extract_project_entries(get("projects")),
            "certifications": extract_certification_entries(get("certifications")),
        }
        result = build_resume(record)                   # candidate_id from content
    except Exception as e:                              # never crash the backend
        return _error(f"Could not parse resume structure: {e}")

    result["error"] = None
    return result


def parse_resume(pdf_path):
    """Resume PDF file -> cleaned record (reads the text, then uses parse_resume_text)."""
    if not isinstance(pdf_path, str) or not pdf_path.lower().endswith(".pdf"):
        return _error(f"Unsupported file type. Only PDF files are supported (got: {pdf_path})")

    try:
        raw_text = extract_text_from_pdf(pdf_path)
    except FileNotFoundError:
        return _error(f"File not found: {pdf_path}")
    except Exception as e:
        return _error(f"Could not read PDF file: {e}")

    if not raw_text or not raw_text.strip():
        return _error("PDF was read but contained no extractable text (may be a scanned image).")

    return parse_resume_text(raw_text)



if __name__ == "__main__":
    test_files = ["sample_resume.pdf", "sample_resume_2.pdf", "not_a_resume.txt", "missing.pdf"]
 
    for path in test_files:
        print("=" * 60)
        print(f"PARSING: {path}")
        print("=" * 60)
 
        parsed = parse_resume(path)
        print(to_json(parsed))
 
        if parsed["error"] is None:
            output_name = path.replace(".pdf", "_parsed.json")
            with open(output_name, "w", encoding="utf-8") as f:
                json.dump(parsed, f, indent=2, ensure_ascii=False, allow_nan=False)
            print(f"\nSaved {output_name}")
        print()
 
