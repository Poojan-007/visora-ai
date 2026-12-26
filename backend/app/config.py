"""Central configuration, loaded from environment variables / .env.

Keeping every tunable value here (model names, paths, keys) means no secrets or
magic strings are hardcoded anywhere else in the codebase.
"""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", extra="ignore")

    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    # Tried in order if the main model is overloaded / unavailable
    # gemini-3.5-flash was removed as a fallback: it took ~100 s per call when benchmarked.
    gemini_fallback_models: str = "gemini-3.1-flash-lite"
    # Hard time caps (seconds). Past them the search goes on without the AI extra.
    llm_parse_timeout_s: float = 5.0  # query understanding: blocks results, so keep it short
    llm_explain_timeout_s: float = 20.0  # explanations load after results, so they can wait longer

    clip_model: str = "ViT-B-32"
    clip_pretrained: str = "laion2b_s34b_b79k"
    # Text-only embedding model for Approach 2 (caption-based retrieval)
    text_embed_model: str = "BAAI/bge-small-en-v1.5"

    images_dir: Path = PROJECT_ROOT / "datasets/images"
    evaluation_dir: Path = PROJECT_ROOT / "evaluation"
    max_upload_mb: int = 8
    # Default weight of the image in combined image+text search (text gets 1 - w)
    default_image_weight: float = 0.6
    # Photo search re-ranking: final = clip_similarity + a*colour_match + b*category_match.
    # Tuned on the evaluation photo queries (see README, section 8).
    photo_colour_boost: float = 0.25
    photo_category_boost: float = 0.08
    photo_candidates: int = 150

    # ---- Public-deployment protection (see app/utils/security.py) ----
    admin_token: str | None = None  # required header X-Admin-Token for data-changing endpoints
    search_rate_limit: int = 60  # search requests per visitor ...
    search_rate_window_s: int = 300  # ... per 5 minutes
    llm_calls_per_ip: int = 40  # Gemini calls per visitor ...
    llm_ip_window_s: int = 600  # ... per 10 minutes (then AI extras pause for them)
    llm_daily_limit: int = 450  # Gemini calls per day across ALL visitors (Google free tier is ~500/day per model)
    trust_forwarded_for: bool = True  # behind a hosting proxy (HF Spaces, Render...)

    # Gemini list price, USD per 1M tokens (standard tier, checked 2026-12-26:
    # https://ai.google.dev/gemini-api/docs/pricing). Output includes thinking tokens.
    gemini_price_input_per_m: float = 0.30
    gemini_price_output_per_m: float = 2.50

    # SQLite file stores product metadata (name, price, brand, ...).
    # SQLAlchemy is used, so PostgreSQL later only needs a different DATABASE_URL.
    database_url: str = f"sqlite:///{PROJECT_ROOT / 'backend/data/visora.sqlite3'}"
    chroma_dir: Path = PROJECT_ROOT / "backend/data/chroma_db"


@lru_cache
def get_settings() -> Settings:
    return Settings()
