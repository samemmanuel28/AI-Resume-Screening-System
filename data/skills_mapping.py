import pandas as pd
import json
from skills_master import SKILL_ALIASES

df = pd.read_csv("resumes_clean.csv")


def normalize_skills(skills_json):
    try:
        skills_list = json.loads(skills_json)
    except (json.JSONDecodeError, TypeError):
        return json.dumps([])

    normalized = set()
    for skill in skills_list:
        key = skill.strip().lower()
        if key in SKILL_ALIASES:
            normalized.add(SKILL_ALIASES[key])
        else:
            normalized.add(skill.strip())

    return json.dumps(sorted(normalized))


df["skills_list"] = df["skills_list"].apply(normalize_skills)

print(df["skills_list"].iloc[0])
print(df["skills_list"].iloc[1])

df.to_csv("resumes_clean.csv", index=False)
print("Updated resumes_clean.csv with normalized skills")