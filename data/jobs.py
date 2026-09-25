import kagglehub
import pandas as pd
import os

path = kagglehub.dataset_download("arshkon/linkedin-job-postings")
print("Dataset downloaded to:", path)

print(os.listdir(path))
postings_path = os.path.join(path, "postings.csv")
df_jobs = pd.read_csv(postings_path)

print(df_jobs.shape)
print(df_jobs.columns.tolist())
print(df_jobs.head())
print(df_jobs.isnull().sum())
cols_to_keep = [
    "job_id",
    "title",
    "company_name",
    "location",
    "description",
    "formatted_work_type",
    "formatted_experience_level",
    "remote_allowed",
    "work_type"
]

df_jobs_clean = df_jobs[cols_to_keep].copy()

df_jobs_clean = df_jobs_clean.dropna(subset=["title", "description", "company_name"])

print("Duplicates:", df_jobs_clean.duplicated().sum())
df_jobs_clean = df_jobs_clean.drop_duplicates()

print(df_jobs_clean.shape)
print(df_jobs_clean.head())

df_jobs_clean.to_csv("jobs_clean.csv", index=False)
print("Saved jobs_clean.csv")