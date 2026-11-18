"""
Ranking-quality evaluation for the resume screening system.

Compares the system's stored rankings with a list of candidates a human judged relevant
for each job, and reports Precision@k, Recall@k, nDCG@k and MAP (mean average precision).

Where the "relevant" list comes from (pick one):
  --labels FILE.csv     a CSV with columns job_id,candidate_id (one row per relevant candidate),
                        e.g. a recruiter's manual shortlist. See scripts/relevance_labels_template.csv
  --from-status         use the candidates recruiters marked "shortlisted" on the Rankings page

Usage (from the repo root, with DATABASE_URL set as in backend/.env):
  python scripts/evaluate_ranking.py --labels my_labels.csv
  python scripts/evaluate_ranking.py --from-status --k 5 10 20
  python scripts/evaluate_ranking.py --labels my_labels.csv --csv-out results.csv

Only jobs that have both rankings and at least one relevant candidate are evaluated.
It only reads the database; nothing is changed.
"""
import argparse
import csv
import math
import os
import sys
from collections import defaultdict
from pathlib import Path


def load_env():
    """Pick up DATABASE_URL from backend/.env if it isn't already set."""
    if os.getenv("DATABASE_URL"):
        return
    env_file = Path(__file__).resolve().parent.parent / "backend" / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("DATABASE_URL") and "=" in line:
                os.environ["DATABASE_URL"] = line.split("=", 1)[1].strip().strip('"').strip("'")


def read_labels(path):
    relevant = defaultdict(set)
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = {"job_id", "candidate_id"} - set(reader.fieldnames or [])
        if missing:
            sys.exit(f"{path} needs the columns job_id,candidate_id (missing: {', '.join(sorted(missing))})")
        for row in reader:
            job_id, cand_id = (row.get("job_id") or "").strip(), (row.get("candidate_id") or "").strip()
            if job_id and cand_id and not job_id.startswith("#"):
                relevant[job_id].add(cand_id)
    return relevant


def precision_at_k(ranked, relevant, k):
    return sum(1 for c in ranked[:k] if c in relevant) / k


def recall_at_k(ranked, relevant, k):
    return sum(1 for c in ranked[:k] if c in relevant) / len(relevant)


def ndcg_at_k(ranked, relevant, k):
    dcg = sum(1 / math.log2(i + 2) for i, c in enumerate(ranked[:k]) if c in relevant)
    ideal = sum(1 / math.log2(i + 2) for i in range(min(len(relevant), k)))
    return dcg / ideal if ideal else 0.0


def average_precision(ranked, relevant):
    hits, total = 0, 0.0
    for i, c in enumerate(ranked, start=1):
        if c in relevant:
            hits += 1
            total += hits / i
    return total / len(relevant)


def main():
    parser = argparse.ArgumentParser(description="Evaluate stored rankings against human relevance labels.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--labels", help="CSV with columns job_id,candidate_id")
    source.add_argument("--from-status", action="store_true", help="use candidates marked shortlisted in the app")
    parser.add_argument("--k", type=int, nargs="+", default=[5, 10], help="cut-offs for P@k, R@k, nDCG@k (default 5 10)")
    parser.add_argument("--csv-out", help="also write per-job results to this CSV")
    args = parser.parse_args()

    load_env()
    url = os.getenv("DATABASE_URL")
    if not url:
        sys.exit("Set DATABASE_URL (or run from the repo so backend/.env is found).")

    from sqlalchemy import create_engine, text
    engine = create_engine(url)

    with engine.connect() as conn:
        if args.from_status:
            relevant = defaultdict(set)
            for job_id, cand_id in conn.execute(text("SELECT job_id, candidate_id FROM rankings WHERE status = 'shortlisted'")):
                relevant[job_id].add(cand_id)
        else:
            relevant = read_labels(args.labels)
        if not relevant:
            sys.exit("No relevant candidates found. Add rows to the labels CSV or shortlist some candidates first.")

        rankings = defaultdict(list)
        rows = conn.execute(text(
            "SELECT job_id, candidate_id FROM rankings WHERE job_id = ANY(:jobs) ORDER BY job_id, overall_score DESC, candidate_id"),
            {"jobs": list(relevant)})
        for job_id, cand_id in rows:
            rankings[job_id].append(cand_id)
        titles = dict(conn.execute(text("SELECT job_id, title FROM jobs WHERE job_id = ANY(:jobs)"), {"jobs": list(relevant)}).all())

    per_job = []
    for job_id in sorted(relevant):
        ranked = rankings.get(job_id, [])
        if not ranked:
            print(f"  skipped {job_id}: no stored rankings for this job")
            continue
        rel = relevant[job_id]
        not_ranked = rel - set(ranked)
        if not_ranked:
            print(f"  note {job_id}: {len(not_ranked)} labelled candidate(s) were never ranked for this job and count as misses")
        row = {"job_id": job_id, "title": titles.get(job_id, ""), "ranked": len(ranked), "relevant": len(rel)}
        for k in args.k:
            row[f"P@{k}"] = precision_at_k(ranked, rel, k)
            row[f"R@{k}"] = recall_at_k(ranked, rel, k)
            row[f"nDCG@{k}"] = ndcg_at_k(ranked, rel, k)
        row["AP"] = average_precision(ranked, rel)
        per_job.append(row)

    if not per_job:
        sys.exit("None of the labelled jobs have stored rankings yet. Rank candidates for them first.")

    metrics = [m for k in args.k for m in (f"P@{k}", f"R@{k}", f"nDCG@{k}")] + ["AP"]
    width = max(len(r["job_id"]) for r in per_job)
    print()
    print(f"{'job':<{width}}  {'rel':>4}  " + "  ".join(f"{m:>8}" for m in metrics))
    for r in per_job:
        print(f"{r['job_id']:<{width}}  {r['relevant']:>4}  " + "  ".join(f"{r[m]:>8.3f}" for m in metrics))
    print("-" * (width + 8 + 10 * len(metrics)))
    means = {m: sum(r[m] for r in per_job) / len(per_job) for m in metrics}
    print(f"{'mean':<{width}}  {'':>4}  " + "  ".join(f"{means[m]:>8.3f}" for m in metrics))
    print(f"\nJobs evaluated: {len(per_job)}   MAP = {means['AP']:.3f}")

    if args.csv_out:
        with open(args.csv_out, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["job_id", "title", "ranked", "relevant"] + metrics)
            writer.writeheader()
            for r in per_job:
                writer.writerow({**r, **{m: round(r[m], 4) for m in metrics}})
            writer.writerow({"job_id": "MEAN", **{m: round(means[m], 4) for m in metrics}})
        print(f"Per-job results written to {args.csv_out}")


if __name__ == "__main__":
    main()
