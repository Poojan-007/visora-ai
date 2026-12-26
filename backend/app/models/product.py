"""Product table: the 'source of truth' for product metadata.

The vector database (ChromaDB) stores embeddings + a copy of the filterable
fields; this table stores the full record shown in the UI.
"""
from sqlalchemy import Boolean, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.db import Base


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(80), index=True)  # e.g. Tshirts, Jeans
    master_category: Mapped[str | None] = mapped_column(String(80))  # Apparel / Footwear
    gender: Mapped[str | None] = mapped_column(String(20), index=True)
    colour: Mapped[str | None] = mapped_column(String(40), index=True)
    brand: Mapped[str | None] = mapped_column(String(80), index=True)
    material: Mapped[str | None] = mapped_column(String(40))
    sizes: Mapped[str | None] = mapped_column(String(120))  # comma-separated, e.g. "S,M,L"
    season: Mapped[str | None] = mapped_column(String(20))
    usage: Mapped[str | None] = mapped_column(String(40))
    price: Mapped[float] = mapped_column(Float, index=True)  # selling price (discounted if on sale)
    mrp: Mapped[float | None] = mapped_column(Float)  # original listed price (MRP)
    fit: Mapped[str | None] = mapped_column(String(40))
    pattern: Mapped[str | None] = mapped_column(String(40))
    sleeve: Mapped[str | None] = mapped_column(String(40))
    image_path: Mapped[str] = mapped_column(String(300))  # relative to datasets/images/

    # Honesty flags: True only when the source had no real value and one was
    # generated at ingestion time (the full Kaggle dataset has real values).
    price_is_synthetic: Mapped[bool] = mapped_column(Boolean, default=True)
    sizes_are_synthetic: Mapped[bool] = mapped_column(Boolean, default=True)

    def size_list(self) -> list[str]:
        return [s for s in (self.sizes or "").split(",") if s]
