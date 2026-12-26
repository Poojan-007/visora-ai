"""Runs the Recall@10 experiment: same queries, same labels, every method.

Methods (each only on the query type it can handle):
  bm25          baseline, text queries   - keyword ranking, no AI
  histogram     baseline, image queries  - colour histogram, no AI
  direct_plain  image queries            - CLIP similarity only (before the colour fix)
  direct        image + text             - CLIP (+ colour-aware re-ranking for photos)
  caption       image + text             - Gemini caption / text -> BGE text embeddings

To compare *retrieval* fairly, the LLM query parser and explanations are
switched off here (use_llm=False): we measure how well each embedding
pipeline ranks products, not how well Gemini extracts filters.
"""
import json
import logging
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from app.config import get_settings
from app.database.db import SessionLocal
from app.evaluation.baselines import get_bm25, get_histogram
from app.evaluation.metrics import hit_at_k, mean, recall_at_k, reciprocal_rank
from app.models.schemas import Approach
from app.services.search_service import SearchError, SearchService
from app.utils.images import load_upload

log = logging.getLogger(__name__)
K = 10

# Query types: image (photo), text (catalogue wording), natural (how shoppers phrase it).
METHODS: dict[str, tuple[str, ...]] = {  # method -> query types it applies to
    "bm25": ("text", "natural"),
    "histogram": ("image",),
    "direct_plain": ("image",),
    "direct": ("image", "text", "natural"),
    "caption": ("image", "text", "natural"),
    "hybrid": ("text", "natural"),     # Reciprocal Rank Fusion of direct + caption
    "app": ("image", "text", "natural"),  # exactly what users get: auto mode + Gemini query understanding
}
QUERY_TYPES = ["image", "text", "natural"]
DEFAULT_METHODS = list(METHODS)

_lock = threading.Lock()
_status: dict = {"running": False, "progress": 0, "total": 0, "error": None}


def queries_path() -> Path:
    return get_settings().evaluation_dir / "queries.json"


def results_path() -> Path:
    return get_settings().evaluation_dir / "results.json"


def load_queries() -> list[dict]:
    p = queries_path()
    if not p.exists():
        raise FileNotFoundError("evaluation/queries.json not found. Run scripts/build_eval_queries.py first.")
    return json.loads(p.read_text())


def status() -> dict:
    return dict(_status)


def _run_one(svc: SearchService, method: str, q: dict, eval_dir: Path) -> tuple[list[int], str | None]:
    """Return (retrieved ids, caption) for one query with one method."""
    if q["type"] == "image":
        data = (eval_dir / q["image"]).read_bytes()
        img, mime = load_upload(data, 20)
        if method == "histogram":
            return get_histogram().search(img, K), None
        if method == "direct_plain":
            boosts = svc.colour_boost, svc.category_boost
            svc.colour_boost = svc.category_boost = 0.0
            try:
                resp = svc.search(approach=Approach.direct, image=img, image_bytes=data, top_k=K, use_llm=False)
            finally:
                svc.colour_boost, svc.category_boost = boosts
        elif method == "app":
            resp = svc.search(approach=Approach.auto, image=img, image_bytes=data, mime_type=mime, top_k=K, use_llm=True)
        else:
            resp = svc.search(approach=Approach(method), image=img, image_bytes=data, mime_type=mime,
                              top_k=K, use_llm=False)
    else:
        if method == "bm25":
            return get_bm25().search(q["text"], K), None
        if method == "hybrid":
            return _rrf([[r.product.id for r in svc.search(approach=a, text=q["text"], top_k=50, use_llm=False).results]
                         for a in (Approach.direct, Approach.caption)])[:K], None
        if method == "app":
            resp = svc.search(approach=Approach.auto, text=q["text"], top_k=K, use_llm=True)
        else:
            resp = svc.search(approach=Approach(method), text=q["text"], top_k=K, use_llm=False)
    return [r.product.id for r in resp.results], resp.caption


def _rrf(rankings: list[list[int]], k: int = 60) -> list[int]:
    """Reciprocal Rank Fusion: score = sum 1/(k + rank) over the input rankings."""
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, pid in enumerate(ranking, 1):
            scores[pid] = scores.get(pid, 0.0) + 1.0 / (k + rank)
    return sorted(scores, key=lambda p: -scores[p])


def run_evaluation(approaches: list[str] | None = None, query_types: list[str] | None = None) -> dict:
    methods = [m.value if isinstance(m, Approach) else m for m in (approaches or DEFAULT_METHODS)]
    unknown = [m for m in methods if m not in METHODS]
    if unknown:
        raise ValueError(f"Unknown evaluation methods: {unknown}")
    query_types = query_types or QUERY_TYPES
    queries = [q for q in load_queries() if q["type"] in query_types]
    eval_dir = get_settings().evaluation_dir
    jobs = [(m, q) for m in methods for q in queries if q["type"] in METHODS[m]]

    with _lock:
        _status.update(running=True, progress=0, total=len(jobs), error=None)
    per_query: list[dict] = []
    try:
        with SessionLocal() as db:
            svc = SearchService(db)
            for method, q in jobs:
                relevant = set(q["relevant_ids"])
                row = {"query_id": q["id"], "type": q["type"], "approach": method,
                       "label": q["label"], "num_relevant": len(relevant)}
                try:
                    t = time.perf_counter()
                    retrieved, caption = _run_one(svc, method, q, eval_dir)
                    row.update(
                        retrieved=retrieved,
                        hits=sorted(set(retrieved) & relevant),
                        recall_at_10=recall_at_k(retrieved, relevant, K),
                        hit_at_10=hit_at_k(retrieved, relevant, K),
                        rr=reciprocal_rank(retrieved, relevant),
                        latency_ms=round((time.perf_counter() - t) * 1000, 1),
                        caption=caption,
                    )
                except SearchError as exc:
                    row.update(error=str(exc), recall_at_10=None)
                per_query.append(row)
                with _lock:
                    _status["progress"] += 1

        summary = []
        for method in methods:
            for qtype in query_types:
                if qtype not in METHODS[method]:
                    continue
                rows = [r for r in per_query if r["approach"] == method and r["type"] == qtype]
                valid = [r for r in rows if r.get("recall_at_10") is not None]
                summary.append({
                    "approach": method, "type": qtype, "baseline": method in ("bm25", "histogram"),
                    "num_queries": len(rows), "num_valid": len(valid),
                    "invalid_query_ids": [r["query_id"] for r in rows if r.get("recall_at_10") is None],
                    "mean_recall_at_10": mean([r["recall_at_10"] for r in valid]),
                    "mean_hit_at_10": mean([r.get("hit_at_10") for r in valid]),
                    "mrr": mean([r.get("rr") for r in valid]),
                    "mean_latency_ms": mean([r.get("latency_ms") for r in valid]),
                })
        result = {
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "k": K,
            "config": {"clip_model": f"{get_settings().clip_model}/{get_settings().clip_pretrained}",
                       "text_model": get_settings().text_embed_model,
                       "caption_model": get_settings().gemini_model, "use_llm_filters": False},
            "summary": summary,
            "per_query": per_query,
        }
        results_path().write_text(json.dumps(result, indent=2))
        return result
    except Exception as exc:
        log.exception("Evaluation failed")
        with _lock:
            _status["error"] = str(exc)
        raise
    finally:
        with _lock:
            _status["running"] = False


def start_background(approaches=None, query_types=None) -> bool:
    """Start an evaluation in a background thread; False if one is already running."""
    with _lock:
        if _status["running"]:
            return False
        _status["running"] = True  # reserve immediately to avoid double starts

    def _target():
        try:
            run_evaluation(approaches, query_types)
        except Exception:  # already logged + stored in status
            pass

    threading.Thread(target=_target, daemon=True).start()
    return True
