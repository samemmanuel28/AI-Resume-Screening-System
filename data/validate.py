import pandas as pd
import json

print("=" * 50)
print("VALIDATING resumes_clean.csv")
print("=" * 50)

resumes = pd.read_csv("resumes_clean.csv")
print(f"Rows: {len(resumes)}")
print(f"Nulls:\n{resumes.isnull().sum()}\n")

# Check that skills_list/education_list/experience_list are valid JSON
bad_json_count = 0
for col in ["skills_list", "education_list", "experience_list"]:
    for val in resumes[col]:
        try:
            json.loads(val)
        except (json.JSONDecodeError, TypeError):
            bad_json_count += 1
print(f"Rows with broken JSON: {bad_json_count}")

# Check for empty skill lists (resumes with no skills at all)
empty_skills = resumes["skills_list"].apply(lambda x: json.loads(x) == [])
print(f"Resumes with zero skills: {empty_skills.sum()} ({empty_skills.mean()*100:.1f}%)")

# Spot check: print 3 random rows so you can eyeball them
print("\nSpot check (3 random resumes):")
for _, row in resumes.sample(3, random_state=1).iterrows():
    print(f"  City: {row['city']}, Skills: {row['skills_list'][:80]}...")

print("\n" + "=" * 50)
print("VALIDATING jobs_clean.csv")
print("=" * 50)

jobs = pd.read_csv("jobs_clean.csv")
print(f"Rows: {len(jobs)}")
print(f"Nulls:\n{jobs.isnull().sum()}\n")

# Check job_id uniqueness
print(f"Duplicate job_ids: {jobs['job_id'].duplicated().sum()}")

# Check extracted_skills is valid JSON
bad_json_jobs = 0
for val in jobs["extracted_skills"]:
    try:
        json.loads(val)
    except (json.JSONDecodeError, TypeError):
        bad_json_jobs += 1
print(f"Rows with broken JSON in extracted_skills: {bad_json_jobs}")

# What % of jobs got zero skills extracted (expected to be high - most jobs are non-tech)
empty_job_skills = jobs["extracted_skills"].apply(lambda x: json.loads(x) == [])
print(f"Jobs with zero extracted skills: {empty_job_skills.sum()} ({empty_job_skills.mean()*100:.1f}%)")

# Spot check: 3 random jobs that DO have skills, to eyeball quality
with_skills = jobs[~empty_job_skills]
print("\nSpot check (3 random jobs WITH extracted skills):")
for _, row in with_skills.sample(3, random_state=1).iterrows():
    print(f"  Title: {row['title']}, Skills: {row['extracted_skills']}")

print("\nValidation complete.")