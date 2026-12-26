"""Product CRUD. Every write keeps SQLite and the ChromaDB index in sync."""
import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import read_image
from app.utils.security import require_admin
from app.config import get_settings
from app.database.db import get_db
from app.models.product import Product
from app.models.schemas import ProductCreate, ProductOut, ProductUpdate
from app.retrieval.vector_store import get_vector_store
from app.services.product_service import facet_options, index_products, reindex_text, to_out

router = APIRouter(prefix="/api", tags=["products"])


class ProductPage(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[ProductOut]


@router.get("/products", response_model=ProductPage)
def list_products(
    page: int = Query(1, ge=1), page_size: int = Query(24, ge=1, le=100),
    category: str | None = None, gender: str | None = None, colour: str | None = None,
    brand: str | None = None, size: str | None = None, material: str | None = None,
    min_price: float | None = Query(None, ge=0), max_price: float | None = Query(None, ge=0),
    q: str | None = None, sort: str = Query("featured", pattern="^(featured|price_asc|price_desc)$"),
    db: Session = Depends(get_db),
):
    """Browse the catalogue with the same filters as search."""
    stmt = select(Product)
    for col, value in ((Product.category, category), (Product.gender, gender), (Product.colour, colour),
                       (Product.brand, brand), (Product.material, material)):
        if value:
            stmt = stmt.where(col == value)
    if size:
        stmt = stmt.where(("," + Product.sizes + ",").like(f"%,{size},%"))
    if min_price is not None:
        stmt = stmt.where(Product.price >= min_price)
    if max_price is not None:
        stmt = stmt.where(Product.price <= max_price)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Product.name.ilike(like), Product.brand.ilike(like)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    # "featured": a stable shuffle (by id hash) so the first page mixes categories
    order = {"price_asc": Product.price.asc(), "price_desc": Product.price.desc(),
             "featured": ((Product.id * 7919) % 10007).asc()}[sort]
    rows = db.scalars(stmt.order_by(order, Product.id).offset((page - 1) * page_size).limit(page_size)).all()
    return ProductPage(total=total, page=page, page_size=page_size, items=[to_out(p) for p in rows])


@router.get("/products/{product_id}", response_model=ProductOut)
def get_product(product_id: int, db: Session = Depends(get_db)):
    p = db.get(Product, product_id)
    if not p:
        raise HTTPException(404, "Product not found")
    return to_out(p)


@router.post("/products", response_model=ProductOut, status_code=201, dependencies=[Depends(require_admin)])
async def create_product(
    data: str = Form(..., description="Product fields as a JSON string (ProductCreate)"),
    image: UploadFile = File(...), db: Session = Depends(get_db),
):
    """Multipart: `data` = JSON product fields, `image` = product photo."""
    try:
        body = ProductCreate.model_validate(json.loads(data))
    except (json.JSONDecodeError, ValidationError) as exc:
        raise HTTPException(422, f"Invalid product data: {exc}") from exc
    img, _, _ = await read_image(image)
    fields = body.model_dump()
    fields["sizes"] = ",".join(fields["sizes"])
    p = Product(**fields, image_path="", price_is_synthetic=False, sizes_are_synthetic=False)
    db.add(p)
    db.flush()  # assigns p.id
    p.image_path = f"user_{p.id}.jpg"
    img.save(get_settings().images_dir / p.image_path, quality=92)
    db.commit()
    index_products([p])
    return to_out(p)


@router.put("/products/{product_id}", response_model=ProductOut, dependencies=[Depends(require_admin)])
def update_product(product_id: int, body: ProductUpdate, db: Session = Depends(get_db)):
    p = db.get(Product, product_id)
    if not p:
        raise HTTPException(404, "Product not found")
    changes = body.model_dump(exclude_unset=True)
    if "sizes" in changes:
        changes["sizes"] = ",".join(changes["sizes"] or [])
        p.sizes_are_synthetic = False
    if "price" in changes:
        p.price_is_synthetic = False
    for k, v in changes.items():
        setattr(p, k, v)
    db.commit()
    reindex_text(p)  # description text + filter metadata changed; image embedding unchanged
    return to_out(p)


@router.delete("/products/{product_id}", status_code=204, dependencies=[Depends(require_admin)])
def delete_product(product_id: int, db: Session = Depends(get_db)):
    p = db.get(Product, product_id)
    if not p:
        raise HTTPException(404, "Product not found")
    db.delete(p)
    db.commit()
    get_vector_store().delete(product_id)


@router.get("/filters/options", tags=["meta"])
def filter_options(
    category: str | None = None, gender: str | None = None, colour: str | None = None,
    brand: str | None = None, size: str | None = None, material: str | None = None,
    min_price: float | None = Query(None, ge=0), max_price: float | None = Query(None, ge=0),
    db: Session = Depends(get_db),
):
    """Faceted options: each list holds only values that exist given the other
    active filters, each with a product count (e.g. {"value": "Black", "count": 124})."""
    return facet_options(db, {"category": category, "gender": gender, "colour": colour, "brand": brand,
                              "size": size, "material": material, "min_price": min_price, "max_price": max_price})
