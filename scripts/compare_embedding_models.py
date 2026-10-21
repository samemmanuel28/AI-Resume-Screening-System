
import json
import os
import sys
import time
import threading
from pathlib import Path

import numpy as np
import psutil

ROOT = Path(__file__).resolve().parents[1]
ML_DIR = ROOT / "ml"
MATCHING_DIR = ML_DIR / "matching"

sys.path.insert(0, str(ML_DIR))

process = psutil.Process(os.getpid())
peak_rss = 0
stop_sampler = threading.Event()


def sample_memory():
    global peak_rss
    while not stop_sampler.is_set():
        try:
            peak_rss = max(peak_rss, process.memory_info().rss)
        except psutil.Error:
            pass
        stop_sampler.wait(0.05)


def memory_mb():
    return process.memory_info().rss / (1024 * 1024)


def load_json(path):
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def main():
    global peak_rss

    peak_rss = process.memory_info().rss
    sampler = threading.Thread(target=sample_memory, daemon=True)
    sampler.start()
    started = time.perf_counter()

    try:
        from fastembed import TextEmbedding
        from matching.semantic_matcher import (
            build_candidate_text,
            build_job_text,
        )

        candidates = load_json(MATCHING_DIR / "sample_resumes.json")
        jobs = load_json(MATCHING_DIR / "sample_jobs.json")
        job = jobs[0]
        job_text = build_job_text(job)

        print(f"Job: {job.get('title', 'Unknown')}")
        print(f"Candidates: {len(candidates)}")
        print(f"Memory before model load: {memory_mb():.1f} MiB")

        model = TextEmbedding(
            model_name="sentence-transformers/all-MiniLM-L6-v2"
        )
        print(f"Memory after model load: {memory_mb():.1f} MiB")

        texts = [build_candidate_text(c) for c in candidates]
        texts.append(job_text)

        embedding_started = time.perf_counter()
        embeddings = list(model.embed(texts))
        embedding_seconds = time.perf_counter() - embedding_started

        vectors = np.asarray(embeddings, dtype=np.float32)
        candidate_vectors = vectors[:-1]
        job_vector = vectors[-1]

        # FastEmbed embeddings for this model are normalized, so dot
        # product is the cosine similarity.
        similarities = candidate_vectors @ job_vector
        scores = np.clip(similarities, 0.0, 1.0) * 100

        results = sorted(
            [
                {
                    "candidate_id": candidate.get("candidate_id", ""),
                    "candidate_name": candidate.get("name", ""),
                    "semantic_score": round(float(score), 2),
                }
                for candidate, score in zip(candidates, scores)
            ],
            key=lambda item: item["semantic_score"],
            reverse=True,
        )

        print(f"Memory after embedding: {memory_mb():.1f} MiB")
        print(f"Embedding time for all texts: {embedding_seconds:.2f} seconds")
        print(f"Embedding dimensions: {vectors.shape[1]}")
        print("\nTop 10 by semantic score only:")
        for rank, result in enumerate(results, start=1):
            print(
                f"{rank}. {result['candidate_id']} | "
                f"{result['candidate_name']} | "
                f"{result['semantic_score']:.2f}"
            )

    finally:
        stop_sampler.set()
        sampler.join()
        peak_rss = max(peak_rss, process.memory_info().rss)
        print(f"\nPeak process memory: {peak_rss / (1024 * 1024):.1f} MiB")
        print(f"Total elapsed time: {time.perf_counter() - started:.2f} seconds")


if __name__ == "__main__":
    main()
