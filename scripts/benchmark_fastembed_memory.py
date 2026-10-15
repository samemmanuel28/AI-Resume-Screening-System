
import os
import time
import threading

import psutil

process = psutil.Process(os.getpid())
peak_rss = 0
stop_sampler = threading.Event()


def current_rss_mb():
    return process.memory_info().rss / (1024 * 1024)


def sample_memory():
    global peak_rss

    while not stop_sampler.is_set():
        try:
            peak_rss = max(peak_rss, process.memory_info().rss)
        except psutil.Error:
            pass

        stop_sampler.wait(0.05)


def report_memory(label):
    print(f"{label}: {current_rss_mb():.1f} MiB")


def main():
    global peak_rss

    peak_rss = process.memory_info().rss
    sampler = threading.Thread(target=sample_memory, daemon=True)
    sampler.start()
    started = time.perf_counter()

    try:
        report_memory("Before loading FastEmbed")

        from fastembed import TextEmbedding

        model = TextEmbedding(
            model_name="sentence-transformers/all-MiniLM-L6-v2"
        )

        report_memory("After loading FastEmbed")

        texts = [
            "Software engineer experienced in Python, React, AWS, and REST APIs.",
            "Data scientist experienced in machine learning, statistics, and Python.",
            "Senior software engineer with TypeScript, cloud infrastructure, and SQL.",
            "Job requires React, TypeScript, AWS, and software development experience.",
        ]

        ranking_started = time.perf_counter()
        embeddings = list(model.embed(texts))
        ranking_seconds = time.perf_counter() - ranking_started

        report_memory("After embedding test texts")

        print(f"\nTexts embedded: {len(embeddings)}")
        print(f"Embedding dimensions: {len(embeddings[0])}")
        print(f"Embedding time: {ranking_seconds:.2f} seconds")

    finally:
        stop_sampler.set()
        sampler.join()
        peak_rss = max(peak_rss, process.memory_info().rss)

        print(f"\nPeak process memory: {peak_rss / (1024 * 1024):.1f} MiB")
        print(f"Total elapsed time: {time.perf_counter() - started:.2f} seconds")


if __name__ == "__main__":
    main()
