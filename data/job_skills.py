import pandas as pd
import json
import re
from tqdm import tqdm
from skills_master import MASTER_SKILLS, SKILL_ALIASES, AMBIGUOUS_BARE_NAMES

tqdm.pandas()

df = pd.read_csv("jobs_clean.csv")

# Build a lowercase lookup: every known skill term (including aliases) -> canonical name
search_terms = {}
for alias, canonical in SKILL_ALIASES.items():
    search_terms[alias.lower()] = canonical
for skill in MASTER_SKILLS:
    if skill not in AMBIGUOUS_BARE_NAMES:
        search_terms[skill.lower()] = skill

# Build ONE combined regex instead of ~30 separate ones.
# This scans each description a single time instead of 30 times per row.
terms_sorted = sorted(search_terms.keys(), key=len, reverse=True)
combined_pattern = re.compile(
    r'\b(' + '|'.join(re.escape(t) for t in terms_sorted) + r')\b'
)


def extract_skills_from_text(text):
    if not isinstance(text, str):
        return json.dumps([])

    text_lower = text.lower()
    matches = combined_pattern.findall(text_lower)
    found = {search_terms[m] for m in matches}
    return json.dumps(sorted(found))


print("Processing job descriptions... this shows live progress now.")
df["extracted_skills"] = df["description"].progress_apply(extract_skills_from_text)

print(df[["title", "extracted_skills"]].head(10))

df.to_csv("jobs_clean.csv", index=False)
print("Updated jobs_clean.csv with extracted skills")

tech_sample = df[df["title"].str.contains("Software Engineer|Data Scientist|Data Analyst", case=False, na=False)]
print(tech_sample[["title", "extracted_skills"]].head(10))