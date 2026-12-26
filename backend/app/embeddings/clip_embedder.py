"""CLIP embedder: turns images and text into vectors in ONE shared space.

Why this matters (Module 2 / RAG): retrieval works by comparing vectors. CLIP was
trained on image-caption pairs so that a photo of a black T-shirt and the text
"black T-shirt" land close together. That lets us compare image<->image,
text<->text, AND text<->image with plain cosine similarity.

Note: CLIP is an embedding model, not an LLM. It never generates text.
"""
from functools import lru_cache

import numpy as np
import open_clip
import torch
from PIL import Image

from app.config import get_settings


def _pick_device() -> str:
    if torch.backends.mps.is_available():  # Apple Silicon GPU
        return "mps"
    if torch.cuda.is_available():
        return "cuda"
    return "cpu"


class ClipEmbedder:
    def __init__(self, model_name: str, pretrained: str):
        self.device = _pick_device()
        self.model, _, self.preprocess = open_clip.create_model_and_transforms(
            model_name, pretrained=pretrained
        )
        self.model = self.model.to(self.device).eval()
        self.tokenizer = open_clip.get_tokenizer(model_name)

    @staticmethod
    def _normalize(x: torch.Tensor) -> np.ndarray:
        # L2-normalise so that dot product == cosine similarity.
        x = x / x.norm(dim=-1, keepdim=True)
        return x.float().cpu().numpy()

    @torch.no_grad()
    def embed_images(self, images: list[Image.Image]) -> np.ndarray:
        batch = torch.stack([self.preprocess(img.convert("RGB")) for img in images])
        return self._normalize(self.model.encode_image(batch.to(self.device)))

    @torch.no_grad()
    def embed_texts(self, texts: list[str]) -> np.ndarray:
        tokens = self.tokenizer(texts).to(self.device)
        return self._normalize(self.model.encode_text(tokens))


@lru_cache
def get_clip_embedder() -> ClipEmbedder:
    s = get_settings()
    return ClipEmbedder(s.clip_model, s.clip_pretrained)
