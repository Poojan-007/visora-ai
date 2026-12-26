"""Text-only sentence embedder used by Approach 2 (caption-based retrieval).

Approach 2 deliberately does NOT use CLIP: the uploaded image is first turned
into words by Gemini, and those words are compared against product
descriptions with a dedicated text-embedding model (BGE-small). This makes the
two approaches genuinely different pipelines, which is the point of the
comparison experiment.
"""
from functools import lru_cache

import numpy as np
from sentence_transformers import SentenceTransformer

from app.config import get_settings
from app.embeddings.clip_embedder import _pick_device


class TextEmbedder:
    def __init__(self, model_name: str):
        self.model = SentenceTransformer(model_name, device=_pick_device())

    def embed(self, texts: list[str], batch_size: int = 64) -> np.ndarray:
        return self.model.encode(
            texts, batch_size=batch_size, normalize_embeddings=True, convert_to_numpy=True,
            show_progress_bar=False,
        ).astype(np.float32)


@lru_cache
def get_text_embedder() -> TextEmbedder:
    return TextEmbedder(get_settings().text_embed_model)
