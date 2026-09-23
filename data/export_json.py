import pandas as pd
import json

# ---- Convert resumes_clean.csv -> resumes_clean.json ----
resumes = pd.read_csv("resumes_clean.csv")

resumes_json = []
for _, row in resumes.iterrows():
    resumes_json.append({
        "city": row["city"] if pd.notna(row["city"]) else None,
        "country": row["country"] if pd.notna(row["country"]) else None,
        "summary": row["summary"] if pd.notna(row["summary"]) else None,
        "skills": json.loads(row["skills_list"]),
        "education": json.loads(row["education_list"]),
        "experience": json.loads(row["experience_list"]),
    })

with open("resumes_clean.json", "w", encoding="utf-8") as f:
    json.dump(resumes_json, f, indent=2, ensure_ascii=False)

print(f"Saved resumes_clean.json ({len(resumes_json)} resumes)")


# ---- Convert jobs_clean.csv -> jobs_clean.json ----
jobs = pd.read_csv("jobs_clean.csv")

jobs_json = []
for _, row in jobs.iterrows():
    jobs_json.append({
        "job_id": int(row["job_id"]),
        "title": row["title"],
        "company_name": row["company_name"] if pd.notna(row["company_name"]) else None,
        "location": row["location"],
        "description": row["description"],
        "work_type": row["formatted_work_type"],
        "experience_level": row["formatted_experience_level"] if pd.notna(row["formatted_experience_level"]) else None,
        "remote_allowed": bool(row["remote_allowed"]) if pd.notna(row["remote_allowed"]) else None,
        "skills": json.loads(row["extracted_skills"]),
    })

with open("jobs_clean.json", "w", encoding="utf-8") as f:
    json.dump(jobs_json, f, indent=2, ensure_ascii=False)

print(f"Saved jobs_clean.json ({len(jobs_json)} jobs)")