"""The search pipeline: LLM query understanding + vector retrieval + filters.

    query (image / text / both)
        |  Module 1: Gemini parses text -> filters + clean search_text
        v
    Approach 1 (direct):  CLIP image & text vectors, weighted  -> product_images collection
    Approach 2 (caption): Gemini caption (+ text) -> BGE vector -> product_texts collection
        |  Module 2: ChromaDB nearest-neighbour search WITH metadata filters
        v
    products ranked by cosine similarity  ->  optional grounded LLM explanations
"""
import logging
import statistics
import time
from dataclasses import dataclass, field

import numpy as np
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.embeddings.clip_embedder import get_clip_embedder
from app.embeddings.text_embedder import get_text_embedder
from app.models.product import Product
from app.models.schemas import Approach, Filters, ParsedQuery, SearchResponse, SearchResult
from app.retrieval.attributes import colour_match, get_attribute_detector
from app.retrieval.vector_store import IMAGE_COLLECTION, TEXT_COLLECTION, get_vector_store
from app.services.llm_service import LLMUnavailable, get_llm_service, with_timeout
from app.services.product_service import to_out, vocabulary

log = logging.getLogger(__name__)

# BGE models retrieve better when short queries carry this instruction prefix.
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


class SearchError(RuntimeError):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


@dataclass
class _Ctx:
    timings: dict[str, float] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def timed(self, key: str, start: float) -> None:
        self.timings[key] = round((time.perf_counter() - start) * 1000, 1)


def _normalize(v: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(v)
    return v / n if n else v


def _match_vocab(value: str | None, allowed: list[str]) -> str | None:
    if not value:
        return None
    lookup = {a.lower(): a for a in allowed}
    return lookup.get(value.strip().lower())


class SearchService:
    def __init__(self, db: Session):
        self.db = db
        self.store = get_vector_store()
        self.llm = get_llm_service()
        cfg = get_settings()
        self.colour_boost = cfg.photo_colour_boost
        self.category_boost = cfg.photo_category_boost
        self.photo_candidates = cfg.photo_candidates

    # ------------------------------------------------------------------ public
    def search(
        self, *, approach: Approach, image: Image.Image | None = None, image_bytes: bytes | None = None,
        mime_type: str = "image/jpeg", text: str | None = None, filters: Filters | None = None,
        top_k: int = 10, use_llm: bool = True, explain: bool = False, image_weight: float | None = None,
    ) -> SearchResponse:
        t_total = time.perf_counter()
        ctx = _Ctx()
        filters = filters or Filters()
        text = (text or "").strip() or None
        if image is None and not text:
            raise SearchError("Provide an image, a text query, or both.")

        if approach == Approach.auto:
            approach = Approach.direct if image is not None else Approach.hybrid
        if approach == Approach.hybrid and image is not None:
            approach = Approach.direct  # hybrid fusion is defined for text queries
        explicit = filters
        parsed, search_text, filters = self._understand(text, filters, use_llm, ctx)

        caption = None
        detected = None
        t = time.perf_counter()
        clip_text_vec = None
        if approach == Approach.direct:
            vec, img_vec = self._direct_vector(image, search_text, image_weight)
            collection = IMAGE_COLLECTION
            if img_vec is not None:
                detected = self._detect(img_vec)
        elif approach == Approach.hybrid:
            clip_text_vec = get_clip_embedder().embed_texts([search_text])[0]
            vec = get_text_embedder().embed([BGE_QUERY_PREFIX + search_text])[0]
            collection = TEXT_COLLECTION
        else:
            if image is not None:
                caption = self._caption(image_bytes, mime_type, ctx)
            query_str = ". ".join(s for s in (caption, search_text) if s)
            vec = get_text_embedder().embed([BGE_QUERY_PREFIX + query_str])[0]
            collection = TEXT_COLLECTION
        ctx.timed("embed_ms", t)

        if parsed and parsed.wants_cheaper and filters.max_price is None:
            filters = self._estimate_cheaper_budget(collection, vec, filters, ctx)

        if approach == Approach.hybrid:
            def retrieve(f, c):
                return self._retrieve_hybrid(clip_text_vec, vec, f, top_k, c)
        else:
            def retrieve(f, c):
                return self._retrieve(collection, vec, f, top_k, c, detected=detected)

        results = retrieve(filters, ctx)
        if not results and parsed:
            results, filters = self._relax(retrieve, filters, explicit, ctx)
        if explain:
            self._explain(results, self._describe(text, caption, image is not None), None, ctx)

        ctx.timed("total_ms", t_total)
        return SearchResponse(
            approach=approach, query_text=text, caption=caption, parsed_query=parsed,
            detected=({"colour": detected["colour"], "category": detected["category"]} if detected else None),
            applied_filters=filters, results=results, latency_ms=ctx.timings, notes=ctx.notes,
        )

    def similar_to_product(self, *, product_id: int, approach: Approach, cheaper: bool, filters: Filters,
                           top_k: int = 10, explain: bool = False) -> SearchResponse:
        """Stretch goal: 'find something like this but cheaper' for a catalogue product.

        Similarity comes first (vector search); affordability is a hard filter
        (price < reference price). We never just sort by price.
        """
        t_total = time.perf_counter()
        ctx = _Ctx()
        if approach == Approach.auto:
            approach = Approach.direct
        ref = self.db.get(Product, product_id)
        if ref is None:
            raise SearchError(f"Product {product_id} not found.", 404)
        collection = IMAGE_COLLECTION if approach == Approach.direct else TEXT_COLLECTION
        vec = self.store.get_embedding(collection, product_id)
        if vec is None:
            raise SearchError(f"Product {product_id} is not indexed.", 409)
        if cheaper:
            cap = ref.price - 1
            if filters.max_price is None or filters.max_price > cap:
                filters = filters.model_copy(update={"max_price": cap})
            ctx.notes.append(f"Showing items cheaper than the reference product (₹{ref.price:,.0f}).")
        if not filters.category:
            filters = filters.model_copy(update={"category": ref.category})
        results = self._retrieve(collection, vec, filters, top_k, ctx, exclude_ids={product_id})
        if explain:
            self._explain(results, f"products similar to '{ref.name}' ({ref.colour} {ref.category})",
                          ref.price if cheaper else None, ctx)
        ctx.timed("total_ms", t_total)
        return SearchResponse(
            approach=approach, query_text=f"Similar to #{product_id}: {ref.name}", applied_filters=filters,
            results=results, latency_ms=ctx.timings, notes=ctx.notes,
        )

    # ----------------------------------------------------------------- helpers
    def _understand(self, text: str | None, filters: Filters, use_llm: bool, ctx: _Ctx):
        """Module 1: turn free text into structured filters + a clean description."""
        if not text:
            return None, None, filters
        if not use_llm:
            return None, text, filters
        if not self.llm.available:
            ctx.notes.append("Gemini not configured: query used as-is, no automatic filters.")
            return None, text, filters
        t = time.perf_counter()
        vocab = vocabulary(self.db)
        try:
            parsed: ParsedQuery = with_timeout(self.llm.parse_query, get_settings().llm_parse_timeout_s, text, vocab)
        except LLMUnavailable as exc:
            ctx.notes.append(f"Query understanding skipped ({exc}).")
            return None, text, filters
        finally:
            ctx.timed("parse_ms", t)
        # Only attributes that every product reliably has become HARD filters.
        # Material/fit/style are sparse in the catalogue, so filtering on them would
        # wrongly drop most products; they stay in search_text and influence the
        # embedding similarity instead (soft matching).
        llm_filters = Filters(
            category=parsed.category, colour=parsed.colour, gender=parsed.gender,
            brand=_match_vocab(parsed.brand, vocab["brand"]),
            min_price=parsed.min_price, max_price=parsed.max_price,
        )
        return parsed, parsed.search_text or text, filters.merged_with(llm_filters)

    def _direct_vector(self, image, search_text, image_weight) -> tuple[np.ndarray, np.ndarray | None]:
        """Returns (query vector, raw image vector or None)."""
        clip = get_clip_embedder()
        img_vec = clip.embed_images([image])[0] if image is not None else None
        txt_vec = clip.embed_texts([search_text])[0] if search_text else None
        if img_vec is not None and txt_vec is not None:
            w = get_settings().default_image_weight if image_weight is None else image_weight
            return _normalize(w * img_vec + (1 - w) * txt_vec), img_vec
        return (img_vec if img_vec is not None else txt_vec), img_vec

    def _detect(self, img_vec: np.ndarray) -> dict:
        colours, cats = get_attribute_detector().detect(img_vec)
        return {"colour_probs": colours, "category_probs": cats,
                "colour": max(colours, key=colours.get), "category": max(cats, key=cats.get)}

    def _rerank(self, hits, detected: dict, filters: Filters, products: dict[int, Product]):
        """Photo search: boost candidates whose colour / category match the photo.
        Skipped for attributes the shopper already constrained explicitly."""
        a = 0.0 if filters.colour else self.colour_boost
        b = 0.0 if filters.category else self.category_boost
        if not (a or b):
            return hits
        scored = []
        for pid, sim in hits:
            p = products.get(pid)
            if p is None:
                continue
            bonus = a * colour_match(detected["colour_probs"], p.colour) + b * detected["category_probs"].get(p.category, 0.0)
            scored.append((pid, sim, sim + bonus))
        scored.sort(key=lambda x: -x[2])
        return [(pid, sim) for pid, sim, _ in scored]

    def _caption(self, image_bytes: bytes | None, mime_type: str, ctx: _Ctx) -> str:
        if image_bytes is None:
            raise SearchError("Caption approach needs the raw image bytes.")
        t = time.perf_counter()
        try:
            return self.llm.caption_image(image_bytes, mime_type)
        except LLMUnavailable as exc:
            raise SearchError(f"Caption-based search needs Gemini: {exc}", 503) from exc
        finally:
            ctx.timed("caption_ms", t)

    def _estimate_cheaper_budget(self, collection, vec, filters: Filters, ctx: _Ctx) -> Filters:
        """'Cheaper' without a number: use the median price of the closest matches as the budget."""
        neighbours = self.store.query(collection, vec, 10, filters.model_copy(update={"max_price": None}))
        prices = [p.price for p in self._load([pid for pid, _ in neighbours]).values()]
        if not prices:
            return filters
        budget = round(statistics.median(prices))
        ctx.notes.append(f"'Cheaper' interpreted as below ₹{budget:,} (median price of the closest matches).")
        return filters.model_copy(update={"max_price": budget})

    def _relax(self, retrieve, filters: Filters, explicit: Filters, ctx: _Ctx):
        """Nothing matched the LLM-derived filters: drop them one at a time (least
        important first) and show the closest alternatives. Filters the user set
        explicitly in the UI are never relaxed."""
        dropped = []
        for field in ("colour", "brand", "gender", "category"):
            if getattr(filters, field) and not getattr(explicit, field):
                dropped.append(f"{field} '{getattr(filters, field)}'")
                filters = filters.model_copy(update={field: None})
                results = retrieve(filters, _Ctx())
                if results:
                    ctx.notes = [n for n in ctx.notes if not n.startswith("No products match")]
                    ctx.notes.append(f"No exact matches, so these are the closest alternatives "
                                     f"(relaxed {', '.join(dropped)}).")
                    return results, filters
        return [], filters

    def _retrieve_hybrid(self, clip_vec, bge_vec, filters, top_k, ctx: _Ctx, pool: int = 50, k: int = 60):
        """Reciprocal Rank Fusion of CLIP-text (vs product photos) and BGE (vs product
        descriptions). Measured best overall for text: see README, section 8."""
        t = time.perf_counter()
        lists = [self._retrieve(IMAGE_COLLECTION, clip_vec, filters, pool, _Ctx()),
                 self._retrieve(TEXT_COLLECTION, bge_vec, filters, pool, _Ctx())]
        scores: dict[int, float] = {}
        by_id: dict[int, SearchResult] = {}
        for results in lists:
            for r in results:
                scores[r.product.id] = scores.get(r.product.id, 0.0) + 1.0 / (k + r.rank)
                by_id.setdefault(r.product.id, r)
        best = 2.0 / (k + 1)  # score of an item ranked first by both lists
        ranked = sorted(scores, key=lambda pid: -scores[pid])[:top_k]
        out = [by_id[pid].model_copy(update={"rank": i + 1, "similarity": round(scores[pid] / best, 4)})
               for i, pid in enumerate(ranked)]
        ctx.timed("search_ms", t)
        if not out and not filters.is_empty():
            ctx.notes.append("No products match these filters. Try relaxing price, colour or category.")
        return out

    def _retrieve(self, collection, vec, filters, top_k, ctx: _Ctx, exclude_ids=None,
                  detected: dict | None = None) -> list[SearchResult]:
        t = time.perf_counter()
        rerank = detected is not None and (self.colour_boost or self.category_boost)
        n = max(top_k, self.photo_candidates) if rerank else top_k
        hits = self.store.query(collection, vec, n, filters, exclude_ids)
        products = self._load([pid for pid, _ in hits])
        if rerank:
            hits = self._rerank(hits, detected, filters, products)
        hits = hits[:top_k]
        ctx.timed("search_ms", t)
        results = [
            SearchResult(rank=i + 1, similarity=sim, product=to_out(products[pid]))
            for i, (pid, sim) in enumerate((pid, sim) for pid, sim in hits if pid in products)
        ]
        if not results and not filters.is_empty():
            ctx.notes.append("No products match these filters. Try relaxing price, colour or category.")
        return results

    def _load(self, ids: list[int]) -> dict[int, Product]:
        if not ids:
            return {}
        return {p.id: p for p in self.db.scalars(select(Product).where(Product.id.in_(ids)))}

    @staticmethod
    def _describe(text, caption, has_image) -> str:
        parts = []
        if has_image:
            parts.append(f"an uploaded image ({caption})" if caption else "an uploaded image")
        if text:
            parts.append(f"the text '{text}'")
        return " plus ".join(parts)

    def explain_products(self, query_desc: str, product_ids: list[int], reference_price=None) -> dict[int, str]:
        """Public, on-demand explanations for already-retrieved products."""
        products = self._load(product_ids)
        results = [SearchResult(rank=i + 1, similarity=0.0, product=to_out(products[pid]))
                   for i, pid in enumerate(product_ids) if pid in products]
        ctx = _Ctx()
        self._explain(results, query_desc, reference_price, ctx, include_similarity=False)
        if ctx.notes and not any(r.explanation for r in results):
            raise SearchError(ctx.notes[-1], 503)
        return {r.product.id: r.explanation for r in results if r.explanation}

    def _explain(self, results: list[SearchResult], query_desc: str, reference_price, ctx: _Ctx,
                 include_similarity: bool = True) -> None:
        if not results:
            return
        if not self.llm.available:
            ctx.notes.append("Explanations need Gemini (GEMINI_API_KEY).")
            return
        t = time.perf_counter()
        payload = []
        for r in results:
            p = r.product
            item = {"product_id": p.id, "name": p.name, "category": p.category, "colour": p.colour,
                    "gender": p.gender, "brand": p.brand, "material": p.material, "usage": p.usage,
                    "price": int(round(p.price))}
            if include_similarity:
                item["similarity"] = round(r.similarity, 2)
            if reference_price:
                item["reference_price"] = int(round(reference_price))
            payload.append({k: v for k, v in item.items() if v not in (None, "")})
        try:
            explanations = with_timeout(self.llm.explain_results, get_settings().llm_explain_timeout_s,
                                        query_desc, payload)
            for r in results:
                r.explanation = explanations.get(r.product.id)
        except LLMUnavailable as exc:
            ctx.notes.append(f"Explanations unavailable ({exc}).")
        finally:
            ctx.timed("explain_ms", t)
