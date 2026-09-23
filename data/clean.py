import pandas as pd
import ast
import json
from skills_master import SKILL_ALIASES

df = pd.read_csv("resumes_raw.csv")

print(df.shape)
print(df.columns)
print(df.isnull().sum())

# Drop mostly-empty columns
cols_to_drop = ["certifications", "achievements", "publications", "workshops", "internships", "teaching_experience"]
df = df.drop(columns=cols_to_drop)

print(df.shape)
print(df.columns)

# Drop rows missing key fields
df = df.dropna(subset=["personal_info", "projects"])
print(df.shape)

# Remove duplicate resumes
print("Duplicates:", df.duplicated().sum())
df = df.drop_duplicates()
print(df.shape)


# ---- Extract skills (flat list, matches sample JSON's "skills") ----
def extract_skills(skills_str):
    try:
        skills_dict = ast.literal_eval(skills_str)
    except (ValueError, SyntaxError):
        return []

    flat_skills = []
    technical = skills_dict.get("technical", {})
    for category, items in technical.items():
        for item in items:
            name = item.get("name")
            if name and name != "Unknown":
                flat_skills.append(name)
    return flat_skills


df["skills_list"] = df["skills"].apply(extract_skills)


# ---- Extract education (list of dicts: degree, field, institution) ----
def extract_education(edu_str):
    try:
        edu_list = ast.literal_eval(edu_str)
    except (ValueError, SyntaxError):
        return []

    result = []
    for entry in edu_list:
        degree_info = entry.get("degree", {})
        level = degree_info.get("level", "")
        field = degree_info.get("field", "")
        institution = entry.get("institution", {}).get("name", "")
        result.append({
            "degree": level,
            "field": field,
            "institution": institution
        })
    return result


df["education_list"] = df["education"].apply(extract_education)


# ---- Extract experience (list of dicts: role, company, technologies) ----
# technologies are now normalized against SKILL_ALIASES so they match
# the same vocabulary used everywhere else (skills_list, jobs_clean.csv)
def extract_experience(exp_str):
    try:
        exp_list = ast.literal_eval(exp_str)
    except (ValueError, SyntaxError):
        return []

    result = []
    for entry in exp_list:
        role = entry.get("title", "")
        company = entry.get("company", "")
        tech_env = entry.get("technical_environment", {})
        techs = tech_env.get("technologies", [])
        clean_techs = []
        for t in techs:
            if t and t != "Unknown":
                key = t.strip().lower()
                clean_techs.append(SKILL_ALIASES.get(key, t.strip()))
        result.append({
            "role": role,
            "company": company,
            "technologies": clean_techs
        })
    return result


df["experience_list"] = df["experience"].apply(extract_experience)


# ---- Extract personal_info (city, country, summary) ----
def extract_personal_info(info_str):
    try:
        info = ast.literal_eval(info_str)
    except (ValueError, SyntaxError):
        return "", "", ""

    location = info.get("location", {})
    city = location.get("city", "")
    country = location.get("country", "")
    summary = info.get("summary", "")
    return city, country, summary


info_results = df["personal_info"].apply(extract_personal_info)
df["city"] = info_results.apply(lambda x: x[0])
df["country"] = info_results.apply(lambda x: x[1])
df["summary"] = info_results.apply(lambda x: x[2])


# ---- Build final clean table ----
final_df = df[[
    "city", "country", "summary",
    "skills_list",
    "education_list",
    "experience_list"
]].copy()

# Convert list/dict columns to proper JSON strings (not Python repr)
# so anyone reading the CSV later can use json.loads() directly
final_df["skills_list"] = final_df["skills_list"].apply(json.dumps)
final_df["education_list"] = final_df["education_list"].apply(json.dumps)
final_df["experience_list"] = final_df["experience_list"].apply(json.dumps)

print(final_df.shape)
print(final_df.head())
print(final_df["education_list"].iloc[0])
print(final_df["experience_list"].iloc[0])

final_df.to_csv("resumes_clean.csv", index=False)
print("Saved resumes_clean.csv")