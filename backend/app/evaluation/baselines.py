"""Non-AI baselines, so the evaluation shows what the AI actually adds.

* BM25 (text queries): the classic keyword ranking function used by traditional
  search engines. Scores products by shared words with the query, weighting
  rare words (e.g. a brand) more than common ones, normalised by text length.
* Colour histogram (image queries): classic content-based image retrieval.
  Compares the distribution of colours in the query photo with each product
  photo (HSV histogram, histogram intersection). No learning involved.

Both rank the SAME catalogue and are scored with the SAME labels as the AI
pipelines.
"""
import re
from functools import lru_cache

import numpy as np
from PIL import Image
from rank_bm25 import BM25Okapi
from sqlalchemy import select

from app.config import get_settings
from app.database.db import SessionLocal
from app.models.product import Product
from app.services.product_service import product_text

_TOKEN = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    tokens = _TOKEN.findall(text.lower())
    # light normalisation so "t-shirt"/"tshirts" and "shoes"/"shoe" meet
    out = []
    for t in tokens:
        if t == "t":
            continue
        if t in {"tshirt", "tshirts", "tee", "tees"}:
            t = "shirt_t"
        elif len(t) > 3 and t.endswith("s"):
            t = t[:-1]
        out.append(t)
    return out


class BM25Baseline:
    def __init__(self):
        with SessionLocal() as db:
            products = db.scalars(select(Product).order_by(Product.id)).all()
        self.ids = [p.id for p in products]
        self.bm25 = BM25Okapi([tokenize(product_text(p)) for p in products])

    def search(self, query: str, k: int = 10) -> list[int]:
        scores = self.bm25.get_scores(tokenize(query))
        top = np.argsort(-scores)[:k]
        return [self.ids[i] for i in top]


def _hsv_hist(img: Image.Image) -> np.ndarray:
    """8x4x4 HSV histogram of the central region (product photos are centred), L1-normalised."""
    img = img.convert("RGB")
    w, h = img.size
    img = img.crop((int(w * 0.15), int(h * 0.1), int(w * 0.85), int(h * 0.9))).resize((64, 64))
    hsv = np.asarray(img.convert("HSV"), dtype=np.int32).reshape(-1, 3)
    # ignore near-white background pixels (studio shots): low saturation + high value
    keep = ~((hsv[:, 1] < 25) & (hsv[:, 2] > 230))
    hsv = hsv[keep] if keep.sum() > 50 else hsv
    hist, _ = np.histogramdd(hsv, bins=(8, 4, 4), range=((0, 256), (0, 256), (0, 256)))
    hist = hist.ravel().astype(np.float32)
    return hist / max(hist.sum(), 1.0)


class ColourHistogramBaseline:
    def __init__(self):
        images_dir = get_settings().images_dir
        with SessionLocal() as db:
            rows = db.execute(select(Product.id, Product.image_path).order_by(Product.id)).all()
        self.ids = [r.id for r in rows]
        self.hists = np.stack([_hsv_hist(Image.open(images_dir / r.image_path)) for r in rows])

    def search(self, image: Image.Image, k: int = 10) -> list[int]:
        q = _hsv_hist(image)
        scores = np.minimum(self.hists, q).sum(axis=1)  # histogram intersection
        top = np.argsort(-scores)[:k]
        return [self.ids[i] for i in top]


@lru_cache
def get_bm25() -> BM25Baseline:
    return BM25Baseline()


@lru_cache
def get_histogram() -> ColourHistogramBaseline:
    return ColourHistogramBaseline()
