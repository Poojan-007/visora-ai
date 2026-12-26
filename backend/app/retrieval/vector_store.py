"""ChromaDB vector store: the 'R' (retrieval) in RAG.

Two collections, one per search approach:
  * product_images -> CLIP image embeddings of every product photo (Approach 1)
  * product_texts  -> BGE text embeddings of every product description (Approach 2)

Each record also carries filterable metadata (price, category, brand, ...), so
Chroma can apply filters *during* the nearest-neighbour search.
"""
from functools import lru_cache
from typing import Any

import chromadb
import numpy as np

from app.config import get_settings
from app.models.product import Product
from app.models.schemas import Filters

IMAGE_COLLECTION = "product_images"
TEXT_COLLECTION = "product_texts"


def product_metadata(p: Product) -> dict[str, Any]:
    """Flatten a product into Chroma metadata (scalars only)."""
    meta: dict[str, Any] = {
        "price": float(p.price),
        "category": p.category or "",
        "brand": p.brand or "",
        "gender": p.gender or "",
        "colour": p.colour or "",
        "material": p.material or "",
    }
    # Chroma metadata must be scalar, so sizes become one boolean flag each.
    for size in p.size_list():
        meta[f"size_{size}"] = True
    return meta


def build_where(filters: Filters) -> dict | None:
    """Translate API filters into a Chroma `where` clause."""
    clauses: list[dict] = []
    if filters.min_price is not None:
        clauses.append({"price": {"$gte": float(filters.min_price)}})
    if filters.max_price is not None:
        clauses.append({"price": {"$lte": float(filters.max_price)}})
    for field in ("category", "brand", "gender", "colour", "material"):
        value = getattr(filters, field)
        if value:
            clauses.append({field: {"$eq": value}})
    if filters.size:
        clauses.append({f"size_{filters.size}": {"$eq": True}})
    if not clauses:
        return None
    return clauses[0] if len(clauses) == 1 else {"$and": clauses}


class VectorStore:
    def __init__(self, path: str):
        self.client = chromadb.PersistentClient(path=path)
        # cosine space: distance = 1 - cosine_similarity
        self.images = self.client.get_or_create_collection(IMAGE_COLLECTION, metadata={"hnsw:space": "cosine"})
        self.texts = self.client.get_or_create_collection(TEXT_COLLECTION, metadata={"hnsw:space": "cosine"})

    def _collection(self, name: str):
        return self.images if name == IMAGE_COLLECTION else self.texts

    def upsert(self, name: str, ids: list[int], embeddings: np.ndarray, metadatas: list[dict]) -> None:
        self._collection(name).upsert(
            ids=[str(i) for i in ids], embeddings=embeddings.tolist(), metadatas=metadatas
        )

    def update_metadata(self, product: Product) -> None:
        meta = product_metadata(product)
        for col in (self.images, self.texts):
            if col.get(ids=[str(product.id)])["ids"]:
                col.update(ids=[str(product.id)], metadatas=[meta])

    def delete(self, product_id: int) -> None:
        for col in (self.images, self.texts):
            col.delete(ids=[str(product_id)])

    def query(self, name: str, embedding: np.ndarray, top_k: int, filters: Filters,
              exclude_ids: set[int] | None = None) -> list[tuple[int, float]]:
        """Return [(product_id, cosine_similarity)] sorted by similarity, best first."""
        exclude_ids = exclude_ids or set()
        col = self._collection(name)
        n = col.count()
        if n == 0:
            return []
        res = col.query(
            query_embeddings=[embedding.tolist()],
            n_results=min(top_k + len(exclude_ids), n),
            where=build_where(filters),
        )
        out = []
        for pid, dist in zip(res["ids"][0], res["distances"][0]):
            if int(pid) in exclude_ids:
                continue
            out.append((int(pid), round(1.0 - float(dist), 4)))
        return out[:top_k]

    def get_embedding(self, name: str, product_id: int) -> np.ndarray | None:
        got = self._collection(name).get(ids=[str(product_id)], include=["embeddings"])
        if not got["ids"]:
            return None
        return np.asarray(got["embeddings"][0], dtype=np.float32)

    def counts(self) -> dict[str, int]:
        return {IMAGE_COLLECTION: self.images.count(), TEXT_COLLECTION: self.texts.count()}


@lru_cache
def get_vector_store() -> VectorStore:
    path = get_settings().chroma_dir
    path.mkdir(parents=True, exist_ok=True)
    return VectorStore(str(path))
