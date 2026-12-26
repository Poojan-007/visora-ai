"""Stage 1 smoke test: does CLIP load, and does text<->image matching make sense?

We draw two simple synthetic "products" (a black and a white square shirt shape)
and check that CLIP scores the matching colour description highest.
Run from backend/:  ../.venv/bin/python scripts/smoke_test_clip.py
"""
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.embeddings.clip_embedder import get_clip_embedder  # noqa: E402


def draw_tshirt(colour: str) -> Image.Image:
    img = Image.new("RGB", (224, 224), "lightgrey")
    d = ImageDraw.Draw(img)
    # crude T-shirt silhouette: body + two sleeves
    d.rectangle([62, 60, 162, 200], fill=colour)
    d.polygon([(62, 60), (20, 95), (40, 120), (62, 100)], fill=colour)
    d.polygon([(162, 60), (204, 95), (184, 120), (162, 100)], fill=colour)
    return img


t0 = time.time()
emb = get_clip_embedder()
print(f"Loaded CLIP on device={emb.device} in {time.time() - t0:.1f}s")

images = [draw_tshirt("black"), draw_tshirt("white")]
texts = ["a black t-shirt", "a white t-shirt"]
img_vecs = emb.embed_images(images)
txt_vecs = emb.embed_texts(texts)
print(f"Embedding dimension: {img_vecs.shape[1]}")

sims = img_vecs @ txt_vecs.T  # cosine similarity (vectors are normalised)
for i, name in enumerate(["black shirt image", "white shirt image"]):
    best = texts[sims[i].argmax()]
    print(f"{name}: " + ", ".join(f"'{t}'={s:.3f}" for t, s in zip(texts, sims[i])) + f"  -> best: '{best}'")

ok = sims[0].argmax() == 0 and sims[1].argmax() == 1
print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
