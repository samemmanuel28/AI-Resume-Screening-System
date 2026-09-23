from datasets import load_dataset

ds = load_dataset("datasetmaster/resumes")
print(ds)
print(ds["train"][0])
df = ds["train"].to_pandas()
print(df.shape)
df.to_csv("resumes_raw.csv", index=False)