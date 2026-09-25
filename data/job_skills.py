"""
job_skills.py — Extracts skills from job descriptions in jobs_clean.csv.

Each found skill becomes {"raw": text as written in the JD, "normalized": canonical name}.

Speed: still ONE pre-compiled combined regex, scanned once per description.
Fixes vs old version:
  - C++, C#, .NET now match (\\b doesn't work next to + # .)
  - "machine-learning", "CI / CD", "scikit_learn", "Node JS" match (flexible separators)
  - original text kept in "raw" for Sam's semantic matching
  - ambiguous words (go, r, c, excel, spring...) are never matched in free text
"""

import re

import pandas as pd
from tqdm import tqdm

from schema import is_missing, to_json
from skills_master import FREE_TEXT_UNSAFE_KEYS, SKILL_LOOKUP, canonical_skill

INPUT_FILE = "jobs_clean.csv"
OUTPUT_FILE = "jobs_clean.csv"

tqdm.pandas()

# ---------------------------------------------------------------------------
# Build ONE combined regex from every safe lookup key
# ---------------------------------------------------------------------------
_SEP = r"[\s\-_/]+"          # between words: space, hyphen, underscore, slash


def _trie_regex(keys):
    """
    Merge all keys into a prefix tree so shared starts are only checked once
    ("data science", "data analysis", "data mining" all share "data ").
    Much faster than a flat list of 200+ alternatives.
    """
    trie = {}
    for key in keys:
        node = trie
        for ch in key:
            node = node.setdefault(ch, {})
        node[""] = True                        # end-of-term marker

    def build(node, depth=0):
        ends = "" in node
        branches = []
        for ch in sorted(k for k in node if k):
            if ch == " ":
                piece = _SEP
            elif ch == "." and depth > 0:
                piece = r"[.\s]?"                # "Node.js" / "Node JS" / "NodeJS"
            else:
                piece = re.escape(ch)
            branches.append(piece + build(node[ch], depth + 1))
        if not branches:
            return ""
        body = branches[0] if len(branches) == 1 else "(?:" + "|".join(branches) + ")"
        return "(?:" + body + ")?" if ends else body

    return build(trie)


_safe_keys = [k for k in SKILL_LOOKUP if k not in FREE_TEXT_UNSAFE_KEYS]

COMBINED_PATTERN = re.compile(
    r"(?<![\w+#])(?:" + _trie_regex(_safe_keys) + r")(?![\w+#])",
    re.IGNORECASE,
)


def extract_skills(text):
    """Free text -> list of {"raw", "normalized"} (de-duplicated, order of appearance)."""
    if not isinstance(text, str) or is_missing(text):
        return []
    found, seen = [], set()
    for match in COMBINED_PATTERN.finditer(text):
        raw = match.group(0)
        normalized = canonical_skill(raw) or raw
        if normalized.lower() not in seen:
            seen.add(normalized.lower())
            found.append({"raw": raw, "normalized": normalized})
    return found


def extract_skills_json(text):
    return to_json(extract_skills(text), indent=None)


def main():
    df = pd.read_csv(INPUT_FILE)
    print(f"Processing {len(df)} job descriptions...")
    df["extracted_skills"] = df["description"].progress_apply(extract_skills_json)

    print(df[["title", "extracted_skills"]].head(5).to_string())

    tech = df[df["title"].str.contains("Software Engineer|Data Scientist|Data Analyst",
                                       case=False, na=False)]
    print(tech[["title", "extracted_skills"]].head(5).to_string())

    df.to_csv(OUTPUT_FILE, index=False)
    print(f"Updated {OUTPUT_FILE} with extracted skills")


if __name__ == "__main__":
    main()
