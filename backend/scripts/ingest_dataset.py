"""Build the product catalogue: dataset -> SQLite (metadata) -> ChromaDB (embeddings).

Product selection and categories come from "Fashion Product Images" (Param
Aggarwal). Two sources are combined:

  1. Full Kaggle dataset (preferred), extracted to datasets/raw/kaggle/ by
     fetch_kaggle_assets.py / extract_kaggle_subset.py:
       * 1800x2400 photos (stored at 600x800)
       * REAL Myntra price + MRP, brand, sizes, fabric, fit, pattern, sleeves, description
  2. HF mirror ashraq/fashion-product-images-small (60x80 images, no price/size)
     used only as a FALLBACK for any product missing from the Kaggle files:
       * price/sizes generated deterministically and flagged *_is_synthetic

Products NOT sampled into the catalogue stay unseen, and the evaluation script
draws its query images from them, so queries never match themselves. If
evaluation/catalogue_ids.json exists, the same products are reused so existing
evaluation labels stay valid (pass --resample to draw a new sample).

Run from backend/:  ../.venv/bin/python scripts/ingest_dataset.py [--per-category-scale 1.0] [--resample]
"""
import argparse
import json
import logging
import random
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from datasets import load_dataset  # noqa: E402
from PIL import Image  # noqa: E402
import html as html_lib  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.database.db import SessionLocal, engine, init_db  # noqa: E402
from app.models.product import Product  # noqa: E402
from app.retrieval.vector_store import get_vector_store  # noqa: E402
from app.services.product_service import index_products  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("ingest")
for noisy in ("httpx", "huggingface_hub", "sentence_transformers", "chromadb"):
    logging.getLogger(noisy).setLevel(logging.WARNING)

DATASET = "ashraq/fashion-product-images-small"
SEED = 7

# category -> (max products in catalogue, (min INR, max INR) for synthetic price)
CATEGORIES: dict[str, tuple[int, tuple[int, int]]] = {
    "Tshirts": (700, (299, 1999)),
    "Shirts": (500, (499, 2999)),
    "Tops": (300, (299, 1999)),
    "Sweatshirts": (220, (699, 3499)),  # closest match to "hoodies" in this dataset
    "Sweaters": (220, (699, 3999)),
    "Jackets": (220, (1299, 7999)),
    "Dresses": (250, (599, 3999)),
    "Jeans": (350, (799, 3999)),
    "Trousers": (350, (599, 3499)),
    "Shorts": (250, (299, 1499)),
    "Track Pants": (200, (399, 1999)),
    "Casual Shoes": (450, (799, 4999)),  # includes sneakers
    "Sports Shoes": (400, (999, 7999)),
    "Formal Shoes": (250, (999, 5999)),
}
FOOTWEAR = {"Casual Shoes", "Sports Shoes", "Formal Shoes"}
PREMIUM_BRANDS = {
    "Nike", "Adidas", "Puma", "Reebok", "Tommy Hilfiger", "Levis", "Lee", "Wrangler", "Converse",
    "Clarks", "Arrow", "Van Heusen", "Louis Philippe", "United Colors of Benetton", "Gant",
    "Timberland", "Woodland", "Allen Solly", "Jealous 21", "Mango", "Vero Moda", "Lacoste",
}
GENDER_WORDS = {"men", "mens", "men's", "women", "womens", "women's", "boys", "girls", "unisex", "kids"}
MATERIALS = ["Cotton", "Denim", "Leather", "Linen", "Polyester", "Wool", "Silk", "Suede", "Canvas",
             "Fleece", "Knit", "Nylon", "Rayon", "Viscose"]
APPAREL_SIZES = ["XS", "S", "M", "L", "XL", "XXL"]
SHOE_SIZES = [f"UK{n}" for n in range(5, 12)]


def parse_brand(name: str) -> str:
    words = name.split()
    for i, w in enumerate(words):
        if w.lower() in GENDER_WORDS and i > 0:
            return " ".join(words[:i])
    return words[0] if words else ""


def parse_material(name: str, category: str) -> str | None:
    low = name.lower()
    for m in MATERIALS:
        if re.search(rf"\b{m.lower()}\b", low):
            return m
    return "Denim" if category == "Jeans" else None


def synthetic_price(pid: int, category: str, brand: str) -> float:
    rng = random.Random(pid * 7919)
    lo, hi = CATEGORIES[category][1]
    # skew towards the cheaper end; premium brands skew towards the top
    frac = rng.random() ** (0.7 if brand in PREMIUM_BRANDS else 1.6)
    price = lo + frac * (hi - lo)
    return float(max(lo, int(round(price / 100.0)) * 100 - 1))  # e.g. 1299, 2499


def synthetic_sizes(pid: int, category: str) -> list[str]:
    rng = random.Random(pid * 104729)
    scale = SHOE_SIZES if category in FOOTWEAR else APPAREL_SIZES
    start = rng.randint(0, 2)
    length = rng.randint(3, len(scale) - start)
    return scale[start:start + length]


def describe(row: dict, category: str) -> str:
    bits = [row["productDisplayName"].strip() + "."]
    colour, gender = (row.get("baseColour") or "").lower(), (row.get("gender") or "").lower()
    usage, season = (row.get("usage") or "").lower(), row.get("season") or ""
    bits.append(f"A {colour} {category.lower().rstrip('s')} for {gender}".strip() + ".")
    if usage:
        bits.append(f"Suited to {usage} wear" + (f" in {season.lower()}." if season else "."))
    return " ".join(bits)


KAGGLE_DIR = Path(__file__).resolve().parents[2] / "datasets/raw/kaggle"
DISPLAY_SIZE = (600, 800)


def _clean(v) -> str | None:
    v = (str(v).strip() if v is not None else "")
    return v if v and v.upper() not in {"NA", "N/A", "NONE", "-"} else None


def _strip_html(text: str, limit: int = 700) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = re.sub(r"\s+", " ", html_lib.unescape(text)).strip()
    return text[:limit].rsplit(" ", 1)[0] + "…" if len(text) > limit else text


def load_kaggle(pid: int) -> dict | None:
    """Real metadata from the full Kaggle dataset, or None if not downloaded."""
    f = KAGGLE_DIR / "styles" / f"{pid}.json"
    if not f.exists():
        return None
    try:
        d = json.loads(f.read_text())["data"]
    except (ValueError, KeyError):
        return None
    attrs = d.get("articleAttributes") or {}
    sizes = [o.get("value") for o in d.get("styleOptions") or [] if (o.get("name") or "").lower() == "size" and o.get("value")]
    price, mrp = d.get("discountedPrice") or d.get("price"), d.get("price")
    desc = (d.get("productDescriptors") or {}).get("description") or {}
    fabric = _clean(attrs.get("Fabric"))
    return {
        "price": float(price) if price else None,
        "mrp": float(mrp) if mrp else None,
        "brand": _clean(d.get("brandName")),
        "material": fabric.title() if fabric else None,
        "fit": _clean(attrs.get("Fit")),
        "pattern": _clean(attrs.get("Pattern")),
        "sleeve": _clean(attrs.get("Sleeve Length")),
        "sizes": list(dict.fromkeys(sizes)),
        "description": _strip_html(desc.get("value", "") if isinstance(desc, dict) else ""),
    }


def kaggle_image(pid: int) -> Image.Image | None:
    f = KAGGLE_DIR / "images" / f"{pid}.jpg"
    if not f.exists():
        return None
    try:
        img = Image.open(f)
        img.load()
    except OSError:
        return None
    img = img.convert("RGB")
    img.thumbnail(DISPLAY_SIZE, Image.LANCZOS)
    return img


def refresh_query_images(eval_dir: Path) -> int:
    """Replace evaluation query photos with the high-resolution Kaggle versions."""
    qf = eval_dir / "queries.json"
    if not qf.exists():
        return 0
    n = 0
    for q in json.loads(qf.read_text()):
        if q.get("type") == "image" and (img := kaggle_image(q["source_product_id"])):
            img.save(eval_dir / q["image"], quality=90)
            n += 1
    return n


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-category-scale", type=float, default=1.0,
                    help="Multiply the per-category caps (e.g. 0.2 for a quick test run).")
    ap.add_argument("--resample", action="store_true",
                    help="Draw a new product sample instead of reusing evaluation/catalogue_ids.json.")
    args = ap.parse_args()

    settings = get_settings()
    images_dir: Path = settings.images_dir
    images_dir.mkdir(parents=True, exist_ok=True)

    log.info("Loading dataset %s ...", DATASET)
    ds = load_dataset(DATASET, split="train")
    meta_cols = [c for c in ds.column_names if c != "image"]
    meta = ds.select_columns(meta_cols).to_list()

    rng = random.Random(SEED)
    by_cat: dict[str, list[int]] = {}
    for idx, row in enumerate(meta):
        if row["articleType"] in CATEGORIES and row.get("productDisplayName") and row.get("baseColour"):
            by_cat.setdefault(row["articleType"], []).append(idx)

    ids_file = Path(settings.evaluation_dir) / "catalogue_ids.json"
    chosen: list[int] = []
    if ids_file.exists() and not args.resample:
        keep = set(json.loads(ids_file.read_text()))
        chosen = [i for idxs in by_cat.values() for i in idxs if int(meta[i]["id"]) in keep]
        log.info("Reusing the existing catalogue sample (%d products) so evaluation labels stay valid", len(chosen))
    else:
        for cat, idxs in by_cat.items():
            rng.shuffle(idxs)
            cap = max(5, int(CATEGORIES[cat][0] * args.per_category_scale))
            chosen += idxs[:cap]
        log.info("Selected %d products across %d categories", len(chosen), len(by_cat))

    # Schema may have changed (new columns): rebuild the products table from scratch.
    Product.__table__.drop(engine, checkfirst=True)
    init_db()
    store = get_vector_store()
    with SessionLocal() as db:
        for col in (store.images, store.texts):  # fresh index
            existing = col.get(include=[])["ids"]
            for i in range(0, len(existing), 5000):
                col.delete(ids=existing[i:i + 5000])

        products: list[Product] = []
        real_count = low_res = 0
        for n, idx in enumerate(chosen, 1):
            row = meta[idx]
            cat, pid = row["articleType"], int(row["id"])
            name = row["productDisplayName"].strip()
            real = load_kaggle(pid)
            img = kaggle_image(pid)
            if img is None:  # fallback: low-res HF image, 3x Lanczos upscale for display
                small = ds[idx]["image"].convert("RGB")
                img = small.resize((small.width * 3, small.height * 3), Image.LANCZOS)
                low_res += 1
            img.save(images_dir / f"{pid}.jpg", quality=90)
            brand = (real or {}).get("brand") or parse_brand(name)
            has_price = bool(real and real["price"])
            has_sizes = bool(real and real["sizes"])
            real_desc = (real or {}).get("description")
            products.append(Product(
                id=pid, name=name, category=cat,
                description=(describe(row, cat) + (" " + real_desc if real_desc else "")),
                master_category=row.get("masterCategory"), gender=row.get("gender"),
                colour=row.get("baseColour"), brand=brand,
                material=(real or {}).get("material") or parse_material(name, cat),
                fit=(real or {}).get("fit"), pattern=(real or {}).get("pattern"), sleeve=(real or {}).get("sleeve"),
                sizes=",".join(real["sizes"] if has_sizes else synthetic_sizes(pid, cat)),
                season=row.get("season"), usage=row.get("usage"),
                price=real["price"] if has_price else synthetic_price(pid, cat, brand),
                mrp=real["mrp"] if has_price else None,
                image_path=f"{pid}.jpg",
                price_is_synthetic=not has_price, sizes_are_synthetic=not has_sizes,
            ))
            real_count += bool(real)
            if n % 1000 == 0:
                log.info("  prepared %d/%d", n, len(chosen))
        db.add_all(products)
        db.commit()
        log.info("Real Kaggle metadata for %d/%d products; %d fell back to low-res images",
                 real_count, len(products), low_res)

        log.info("Computing CLIP image + BGE text embeddings and indexing in ChromaDB ...")
        t = time.time()
        index_products(products)
        log.info("Indexed in %.0fs: %s", time.time() - t, store.counts())

    catalogue_ids = sorted(int(meta[i]["id"]) for i in chosen)
    out = Path(settings.evaluation_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "catalogue_ids.json").write_text(json.dumps(catalogue_ids))
    log.info("Refreshed %d evaluation query photos with high-res versions", refresh_query_images(out))
    log.info("Done. %d products in SQLite + ChromaDB.", len(products))


if __name__ == "__main__":
    main()
