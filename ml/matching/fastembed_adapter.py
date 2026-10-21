
import numpy as np
from fastembed import TextEmbedding


MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"


class FastEmbedAdapter:
    """Expose FastEmbed through the encode() interface used by the matcher."""

    def __init__(self):
        self.model = TextEmbedding(model_name=MODEL_NAME)

    def encode(self, texts, normalize_embeddings=True):
        embeddings = np.asarray(
            list(self.model.embed(texts)),
            dtype=np.float32,
        )

        if normalize_embeddings:
            norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
            embeddings = embeddings / np.maximum(norms, 1e-12)

        return embeddings
