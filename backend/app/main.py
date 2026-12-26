"""Visora AI — FastAPI application entry point.

Run from backend/:  ../.venv/bin/uvicorn app.main:app --reload --port 8010
API docs:          http://localhost:8010/docs
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import evaluate, products, search
from app.config import get_settings
from app.database.db import init_db
from app.retrieval.vector_store import get_vector_store
from app.services.llm_service import get_llm_service
from app.utils.security import client_ip, current_client_ip, llm_daily_budget, search_limiter

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
for noisy in ("httpx", "huggingface_hub", "sentence_transformers", "chromadb"):
    logging.getLogger(noisy).setLevel(logging.WARNING)
log = logging.getLogger("visora")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    s = get_settings()
    s.images_dir.mkdir(parents=True, exist_ok=True)
    # Warm up: load CLIP + BGE once at startup so the first search isn't slow.
    from app.embeddings.clip_embedder import get_clip_embedder
    from app.embeddings.text_embedder import get_text_embedder

    get_clip_embedder().embed_texts(["warm up"])
    get_text_embedder().embed(["warm up"])
    log.info("Vector index: %s | Gemini: %s", get_vector_store().counts(),
             "configured" if get_llm_service().available else "NOT configured")
    yield


app = FastAPI(
    title="Visora AI — Visual Product Search",
    description="Multimodal product search: CLIP + ChromaDB retrieval (RAG) with Gemini query understanding, "
                "captions and explanations.",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5180", "http://127.0.0.1:5180"],
    allow_methods=["*"], allow_headers=["*"],
)


@app.middleware("http")
async def protect(request: Request, call_next):
    """Remember who is calling (for per-visitor AI budgets) and rate-limit searches."""
    ip = client_ip(request)
    token = current_client_ip.set(ip)
    try:
        if request.url.path.startswith("/api/search") and request.method == "POST":
            if not search_limiter.allow(ip):
                wait = search_limiter.retry_after(ip)
                when = f"{round(wait / 60)} minutes" if wait >= 90 else f"{wait} seconds"
                return JSONResponse(
                    {"detail": f"You're searching very fast. Please wait about {when} and try again."},
                    status_code=429, headers={"Retry-After": str(wait)},
                )
        return await call_next(request)
    finally:
        current_client_ip.reset(token)


app.include_router(search.router)
app.include_router(products.router)
app.include_router(evaluate.router)
app.mount("/images", StaticFiles(directory=get_settings().images_dir, check_dir=False), name="images")
app.mount("/eval-assets", StaticFiles(directory=get_settings().evaluation_dir, check_dir=False), name="eval")


@app.get("/api/health", tags=["meta"])
def health():
    return {"status": "ok", "index": get_vector_store().counts(), "gemini": get_llm_service().available,
            "ai_calls_today": llm_daily_budget.used}
