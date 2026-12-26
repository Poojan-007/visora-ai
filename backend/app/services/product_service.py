"""Product CRUD + keeping the vector index in sync with the database."""
from pathlib import Path

import numpy as np
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.embeddings.clip_embedder import get_clip_embedder
from app.embeddings.text_embedder import get_text_embedder
from app.models.product import Product
from app.models.schemas import ProductOut
from app.retrieval.vector_store import IMAGE_COLLECTION, TEXT_COLLECTION, get_vector_store, product_metadata


def to_out(p: Product) -> ProductOut:
    return ProductOut(
        id=p.id, name=p.name, description=p.description, category=p.category,
        master_category=p.master_category, gender=p.gender, colour=p.colour, brand=p.brand,
        material=p.material, sizes=p.size_list(), season=p.season, usage=p.usage, price=p.price,
        mrp=p.mrp, fit=p.fit, pattern=p.pattern, sleeve=p.sleeve,
        image_url=f"/images/{p.image_path}", price_is_synthetic=p.price_is_synthetic,
        sizes_are_synthetic=p.sizes_are_synthetic,
    )


def product_text(p: Product) -> str:
    """The text that represents a product for Approach 2 (text embeddings)."""
    parts = [p.name + "."]
    attrs = [
        ("Category", p.category), ("Colour", p.colour), ("Gender", p.gender), ("Brand", p.brand),
        ("Material", p.material), ("Fit", p.fit), ("Pattern", p.pattern), ("Sleeves", p.sleeve),
        ("Usage", p.usage), ("Season", p.season),
    ]
    parts += [f"{k}: {v}." for k, v in attrs if v]
    if p.description and p.description != p.name:
        parts.append(p.description)
    return " ".join(parts)


def image_file(p: Product) -> Path:
    return get_settings().images_dir / p.image_path


def index_products(products: list[Product], batch_size: int = 64) -> None:
    """Compute both embeddings for each product and upsert them into ChromaDB."""
    clip, text_model, store = get_clip_embedder(), get_text_embedder(), get_vector_store()
    for start in range(0, len(products), batch_size):
        batch = products[start:start + batch_size]
        images = []
        for p in batch:
            with Image.open(image_file(p)) as im:
                images.append(im.convert("RGB"))
        ids = [p.id for p in batch]
        metas = [product_metadata(p) for p in batch]
        store.upsert(IMAGE_COLLECTION, ids, clip.embed_images(images), metas)
        store.upsert(TEXT_COLLECTION, ids, text_model.embed([product_text(p) for p in batch]), metas)


def reindex_text(p: Product) -> None:
    """After a metadata edit, the description embedding must be refreshed too."""
    store = get_vector_store()
    vec: np.ndarray = get_text_embedder().embed([product_text(p)])
    store.upsert(TEXT_COLLECTION, [p.id], vec, [product_metadata(p)])
    store.update_metadata(p)


def vocabulary(db: Session) -> dict[str, list[str]]:
    """Distinct values per filterable field (for the UI and for LLM prompts)."""
    out: dict[str, list[str]] = {}
    for field in ("category", "colour", "gender", "brand", "material", "master_category"):
        col = getattr(Product, field)
        out[field] = sorted(v for (v,) in db.execute(select(col).distinct()) if v)
    sizes: set[str] = set()
    for (s,) in db.execute(select(Product.sizes).distinct()):
        sizes.update(x for x in (s or "").split(",") if x)
    order = ["XS", "S", "M", "L", "XL", "XXL"]
    out["size"] = sorted(sizes, key=lambda x: (order.index(x) if x in order else 100, x))
    return out


FACETS = ("category", "gender", "colour", "brand", "size", "material")
_SIZE_ORDER = ["XXS", "XS", "S", "M", "L", "XL", "XXL", "XXXL"]


def _size_key(s: str):
    if s in _SIZE_ORDER:
        return (0, _SIZE_ORDER.index(s), s)
    digits = "".join(ch for ch in s if ch.isdigit())
    return (1, s.rstrip("0123456789"), int(digits) if digits else 0, s)


def facet_options(db: Session, filters: dict) -> dict:
    """Faceted filter options: for each facet, the values (with counts) that exist
    given all the OTHER active filters. Choosing T-shirts therefore hides shoe
    sizes and leather, while you can still switch between colours.
    The catalogue is small (thousands of rows), so this is computed in Python."""
    rows = db.execute(select(Product.category, Product.gender, Product.colour, Product.brand,
                             Product.sizes, Product.material, Product.price)).all()
    lo, hi = filters.get("min_price"), filters.get("max_price")

    def matches(r, skip: str | None) -> bool:
        if lo is not None and r.price < lo or hi is not None and r.price > hi:
            return False
        for f in FACETS:
            want = filters.get(f)
            if not want or f == skip:
                continue
            if f == "size":
                if want not in (r.sizes or "").split(","):
                    return False
            elif getattr(r, f) != want:
                return False
        return True

    out: dict = {}
    for f in FACETS:
        counts: dict[str, int] = {}
        for r in rows:
            if not matches(r, skip=f):
                continue
            values = (r.sizes or "").split(",") if f == "size" else [getattr(r, f)]
            for v in values:
                if v:
                    counts[v] = counts.get(v, 0) + 1
        keys = sorted(counts, key=_size_key) if f == "size" else sorted(counts)
        out[f] = [{"value": k, "count": counts[k]} for k in keys]
    in_scope = [r.price for r in rows if matches(r, skip=None)]
    out["price_range"] = [min(in_scope), max(in_scope)] if in_scope else [0, 0]
    out["total"] = len(in_scope)
    return out
