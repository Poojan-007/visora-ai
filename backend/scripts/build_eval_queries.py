"""Build the evaluation set: 40 image queries + 40 text queries with ground truth.

How ground truth is defined
---------------------------
A product is *relevant* to a query when it has the same category, colour and
gender as the query item (e.g. "Women / Maroon / Jackets"). We only use groups
that have 3-12 relevant products in the catalogue, so Recall@10 can reach 100%.

* Image query: a photo of a product from that group that is NOT in the
  catalogue (held out at ingestion), so a query never retrieves itself.
* Text query: a plain description of the group, e.g. "women's maroon jacket".

Labels come from the dataset's own attributes. Open evaluation/review.html to
manually check every query against its relevant products, and set
"verified": true (or remove bad ids) in queries.json.

Run from backend/ after ingestion:  ../.venv/bin/python scripts/build_eval_queries.py
"""
import html
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from datasets import load_dataset  # noqa: E402
from PIL import Image  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.database.db import SessionLocal  # noqa: E402
from app.models.product import Product  # noqa: E402

N_QUERIES = 40
MIN_REL, MAX_REL = 3, 12
SEED = 11
PHRASE = {
    "Tshirts": "t-shirt", "Shirts": "shirt", "Tops": "top", "Sweatshirts": "sweatshirt",
    "Sweaters": "sweater", "Jackets": "jacket", "Dresses": "dress", "Jeans": "jeans",
    "Trousers": "trousers", "Shorts": "shorts", "Track Pants": "track pants",
    "Casual Shoes": "casual shoes", "Sports Shoes": "sports shoes", "Formal Shoes": "formal shoes",
}
GENDER = {"Men": "men's", "Women": "women's", "Boys": "boys'", "Girls": "girls'", "Unisex": "unisex"}


def main() -> None:
    s = get_settings()
    out_dir = s.evaluation_dir
    img_dir = out_dir / "query_images"
    img_dir.mkdir(parents=True, exist_ok=True)

    with SessionLocal() as db:
        products = db.scalars(select(Product)).all()
    catalogue = {p.id for p in products}
    groups: dict[tuple, list[int]] = defaultdict(list)
    for p in products:
        groups[(p.category, p.colour, p.gender)].append(p.id)

    ds = load_dataset("ashraq/fashion-product-images-small", split="train")
    meta = ds.select_columns(["id", "articleType", "baseColour", "gender", "productDisplayName"]).to_list()
    held_out: dict[tuple, list[int]] = defaultdict(list)
    for idx, r in enumerate(meta):
        key = (r["articleType"], r["baseColour"], r["gender"])
        if key in groups and int(r["id"]) not in catalogue:
            held_out[key].append(idx)

    eligible = [k for k, ids in groups.items() if MIN_REL <= len(ids) <= MAX_REL and held_out.get(k)]
    rng = random.Random(SEED)
    rng.shuffle(eligible)
    # round-robin over categories for diversity
    by_cat: dict[str, list[tuple]] = defaultdict(list)
    for k in eligible:
        by_cat[k[0]].append(k)
    picked: list[tuple] = []
    while len(picked) < N_QUERIES and any(by_cat.values()):
        for cat in sorted(by_cat):
            if by_cat[cat] and len(picked) < N_QUERIES:
                picked.append(by_cat[cat].pop())
    print(f"{len(eligible)} eligible groups, picked {len(picked)}")

    queries = []
    for n, key in enumerate(picked, 1):
        cat, colour, gender = key
        label = f"{gender} / {colour} / {cat}"
        relevant = sorted(groups[key])
        idx = rng.choice(held_out[key])
        src = meta[idx]
        img: Image.Image = ds[idx]["image"].convert("RGB")
        fname = f"query_images/q{n:02d}_{src['id']}.jpg"
        img.resize((img.width * 3, img.height * 3), Image.LANCZOS).save(out_dir / fname, quality=92)
        common = {"label": label, "group": {"category": cat, "colour": colour, "gender": gender},
                  "relevant_ids": relevant, "verified": False}
        queries.append({"id": f"img-{n:02d}", "type": "image", "image": fname,
                        "source_product_id": int(src["id"]), "source_name": src["productDisplayName"], **common})
        text = f"{GENDER.get(gender, gender.lower())} {colour.lower()} {PHRASE.get(cat, cat.lower())}"
        queries.append({"id": f"txt-{n:02d}", "type": "text", "text": text, **common})

    (out_dir / "queries.json").write_text(json.dumps(queries, indent=2))
    write_review_page(out_dir, queries, {p.id: p for p in products})
    print(f"Wrote {len(queries)} queries to {out_dir / 'queries.json'} and review page review.html")


def write_review_page(out_dir: Path, queries: list[dict], products: dict[int, Product]) -> None:
    """A static page to manually verify every query's ground-truth labels."""
    rows = []
    for q in (q for q in queries if q["type"] == "image"):
        rel = "".join(
            f'<figure><img src="../datasets/images/{products[i].image_path}"><figcaption>#{i}<br>'
            f'{html.escape(products[i].name)}</figcaption></figure>' for i in q["relevant_ids"])
        rows.append(
            f'<section><h2>{q["id"]} — {html.escape(q["label"])} ({len(q["relevant_ids"])} relevant)</h2>'
            f'<div class="row"><figure class="q"><img src="{q["image"]}"><figcaption>QUERY<br>'
            f'{html.escape(q["source_name"])}</figcaption></figure>{rel}</div></section>')
    page = f"""<!doctype html><meta charset="utf-8"><title>Visora AI — ground truth review</title>
<style>body{{font:14px system-ui;margin:24px;background:#fafafa}} .row{{display:flex;gap:8px;flex-wrap:wrap}}
figure{{margin:0;width:120px;background:#fff;border:1px solid #ddd;padding:4px}} figure.q{{border:2px solid #4f46e5}}
img{{width:100%}} figcaption{{font-size:11px}} section{{margin-bottom:28px}}</style>
<h1>Ground-truth review ({len(rows)} image queries)</h1>
<p>Each query (blue border) should look like the same kind of product as every item to its right.
Remove wrong ids from <code>queries.json</code> and set <code>"verified": true</code> once checked.</p>
{''.join(rows)}"""
    (out_dir / "review.html").write_text(page)


if __name__ == "__main__":
    main()
