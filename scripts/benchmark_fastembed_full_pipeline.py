
import os
import sys
import time
import threading
from pathlib import Path

import numpy as np
import psutil

ROOT = Path(__file__).resolve().parents[1]
ML_DIR = ROOT / "ml"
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


class FastEmbedAdapter:
    """Provide the encode() interface expected by the existing matcher."""

    def __init__(self):
        from fastembed import TextEmbedding

        self.model = TextEmbedding(
            model_name="sentence-transformers/all-MiniLM-L6-v2"
        )

    def encode(self, texts, normalize_embeddings=True):
        vectors = np.asarray(
            list(self.model.embed(texts)),
            dtype=np.float32,
        )

        if normalize_embeddings:
            norms = np.linalg.norm(vectors, axis=1, keepdims=True)
            vectors = vectors / np.maximum(norms, 1e-12)

        return vectors


def main():
    global peak_rss

    peak_rss = process.memory_info().rss
    sampler = threading.Thread(target=sample_memory, daemon=True)
    sampler.start()
    started = time.perf_counter()

    try:
        # These imports must not load SentenceTransformer/PyTorch.
        from matching.matcher import load_json
        from matching.matching_engine import evaluate_candidate
        from ranking.ranker import rank_candidates

        candidates = load_json("sample_resumes.json")
        jobs = load_json("sample_jobs.json")
        job = jobs[0]

        print(f"Job: {job.get('title', 'Unknown')}")
        print(f"Candidates: {len(candidates)}")
        print(f"Memory before model load: {memory_mb():.1f} MiB")

        model = FastEmbedAdapter()
        print(f"Memory after model load: {memory_mb():.1f} MiB")

        ranking_started = time.perf_counter()
        results = []

        for candidate in candidates:
            result = evaluate_candidate(candidate, job, model)
            result["candidate_name"] = candidate.get("name", "")
            results.append(result)

        ranked = rank_candidates(results)
        ranking_seconds = time.perf_counter() - ranking_started

        print(f"Memory after ranking: {memory_mb():.1f} MiB")
        print(f"Ranking time: {ranking_seconds:.2f} seconds")
        print(f"Results returned: {len(ranked)}")

        print("\nTop 10 full-pipeline results:")
        for position, result in enumerate(ranked, start=1):
            print(
                f"{position}. "
                f"{result.get('candidate_id', 'Unknown')} | "
                f"{result.get('candidate_name', 'Unknown')} | "
                f"Overall: {result.get('overall_score', 'N/A')} | "
                f"Semantic: {result.get('score_breakdown', {}).get('semantic_similarity', 'N/A')}"
            )

    finally:
        stop_sampler.set()
        sampler.join()
        peak_rss = max(peak_rss, process.memory_info().rss)

        print(f"\nPeak process memory: {peak_rss / (1024 * 1024):.1f} MiB")
        print(f"Total elapsed time: {time.perf_counter() - started:.2f} seconds")


if __name__ == "__main__":
    main()
