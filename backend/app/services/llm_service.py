"""Gemini-powered LLM features (Module 1: LLM fundamentals).

Three jobs, each a small, well-scoped prompt:
  1. parse_query     natural-language request -> validated structured JSON
  2. caption_image   product photo -> descriptive caption (used by Approach 2)
  3. explain_results why each retrieved product matches, grounded ONLY in metadata

Structured output: we pass a Pydantic schema as `response_schema`, so Gemini
must answer with JSON matching it, and we validate it again on our side.
"""
import contextvars
import hashlib
import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from functools import lru_cache

from google import genai
from google.genai import types
from pydantic import BaseModel, ValidationError

from app.config import get_settings
from app.database.db import SessionLocal
from app.models.cache import CaptionCache
from app.models.schemas import ParsedQuery

log = logging.getLogger(__name__)

# Token accounting: every successful Gemini call appends its usage here, so we can
# measure cost per request (scripts/benchmark.py). Reset by the caller.
from contextvars import ContextVar  # noqa: E402

llm_usage: ContextVar[list | None] = ContextVar("llm_usage", default=None)


def _record_usage(model: str, resp) -> None:
    sink = llm_usage.get()
    meta = getattr(resp, "usage_metadata", None)
    if sink is None or meta is None:
        return
    sink.append({
        "model": model,
        "input": getattr(meta, "prompt_token_count", 0) or 0,
        "output": (getattr(meta, "candidates_token_count", 0) or 0) + (getattr(meta, "thoughts_token_count", 0) or 0),
    })


class LLMUnavailable(RuntimeError):
    """Raised when Gemini is not configured or the call fails."""


# Worker threads for time-capped Gemini calls. A call that overruns keeps running
# in its thread (an HTTP request can't be cancelled safely) but nobody waits for it.
_POOL = ThreadPoolExecutor(max_workers=8, thread_name_prefix="gemini")


def with_timeout(fn, timeout_s: float, *args, **kwargs):
    """Run fn(*args) with a hard time cap. contextvars (the visitor's IP for AI
    budgets, token accounting) are copied into the worker thread, so limits
    still apply to that visitor."""
    ctx = contextvars.copy_context()
    future = _POOL.submit(ctx.run, fn, *args, **kwargs)
    try:
        return future.result(timeout=timeout_s)
    except FutureTimeout as exc:
        raise LLMUnavailable(f"timed out after {timeout_s:g}s") from exc


class _Explanation(BaseModel):
    product_id: int
    explanation: str


class _Explanations(BaseModel):
    items: list[_Explanation]


CAPTION_PROMPT = (
    "You are cataloguing a fashion product photo for an e-commerce search engine. "
    "Describe ONLY the main product in one sentence of at most 30 words. Include: "
    "product type, colour(s), likely gender (men/women/unisex if clear), fit, pattern or graphic, "
    "material if visually obvious, and notable design details. "
    "No brand names unless a logo is clearly readable. No marketing language."
)


class LLMService:
    def __init__(self, api_key: str | None, model: str, fallbacks: list[str] | None = None,
                 timeout_s: int = 45):
        self.model = model
        self.models = [model] + [m for m in (fallbacks or []) if m and m != model]
        self.client = (
            genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=timeout_s * 1000))
            if api_key and not api_key.startswith("your-") else None
        )

    @property
    def available(self) -> bool:
        return self.client is not None

    def _generate(self, contents, schema=None, temperature: float = 0.0):
        """Call Gemini with minimal 'thinking' (these are simple tasks; thinking adds
        a lot of latency), retrying busy/unavailable models and falling back to the
        next model in GEMINI_FALLBACK_MODELS."""
        if not self.client:
            raise LLMUnavailable("GEMINI_API_KEY is not set in .env")
        from app.utils.security import llm_call_allowed  # local import: avoids a cycle at startup

        allowed, why = llm_call_allowed()
        if not allowed:
            raise LLMUnavailable(why)
        last_exc: Exception | None = None
        for model in self.models:
            for attempt in range(2):
                config = types.GenerateContentConfig(temperature=temperature)
                if schema is not None:
                    config.response_mime_type = "application/json"
                    config.response_schema = schema
                if model.startswith("gemini-3"):
                    config.thinking_config = types.ThinkingConfig(thinking_level="minimal")
                try:
                    resp = self.client.models.generate_content(model=model, contents=contents, config=config)
                    _record_usage(model, resp)
                    return resp
                except Exception as exc:  # network, quota, overload, auth ...
                    last_exc = exc
                    msg = str(exc)
                    transient = any(code in msg for code in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED",
                                                             "timed out", "Timeout"))
                    log.warning("Gemini %s attempt %d failed: %s", model, attempt + 1, msg[:200])
                    if not transient:
                        break  # e.g. bad request / model not found -> try next model
                    time.sleep(1.5 * (attempt + 1))
        raise LLMUnavailable(f"Gemini call failed: {str(last_exc)[:200]}") from last_exc

    # ---------- 1. Query understanding ----------
    def parse_query(self, query: str, vocab: dict[str, list[str]]) -> ParsedQuery:
        prompt = f"""Extract structured shopping filters from the user's request.

Rules:
- Use ONLY these exact values for category, colour, gender (pick the closest match, or null if none fits):
  category: {vocab.get('category', [])}
  colour: {vocab.get('colour', [])}
  gender: {vocab.get('gender', [])}
- Prices are in Indian Rupees. "under 1000" -> max_price 1000; "above 500" -> min_price 500.
- wants_cheaper = true if the user asks for something cheaper/more affordable without giving a number.
- search_text = the visual/descriptive part of the request rewritten as a short product description
  (no price words, no instructions), e.g. "black oversized cotton t-shirt with minimal print".
- Never invent attributes the user did not mention; leave them null.

User request: {query!r}"""
        resp = self._generate(prompt, schema=ParsedQuery)
        try:
            parsed = resp.parsed if isinstance(resp.parsed, ParsedQuery) else ParsedQuery.model_validate_json(resp.text)
        except ValidationError as exc:
            raise LLMUnavailable(f"Gemini returned invalid JSON: {exc}") from exc
        # Second line of defence: drop values outside our catalogue vocabulary.
        for field in ("category", "colour", "gender"):
            allowed = vocab.get(field)
            if allowed and getattr(parsed, field) not in allowed:
                setattr(parsed, field, None)
        if not parsed.search_text:
            parsed.search_text = query
        return parsed

    # ---------- 2. Image captioning ----------
    def caption_image(self, image_bytes: bytes, mime_type: str = "image/jpeg") -> str:
        digest = hashlib.sha256(image_bytes).hexdigest()
        with SessionLocal() as db:
            hit = db.get(CaptionCache, digest)
            if hit and hit.model == self.model:
                return hit.caption
        resp = self._generate([types.Part.from_bytes(data=image_bytes, mime_type=mime_type), CAPTION_PROMPT])
        caption = (resp.text or "").strip()
        if not caption:
            raise LLMUnavailable("Gemini returned an empty caption")
        with SessionLocal() as db:
            db.merge(CaptionCache(image_sha256=digest, model=self.model, caption=caption))
            db.commit()
        return caption

    # ---------- 3. Grounded explanations ----------
    def explain_results(self, query_desc: str, products: list[dict]) -> dict[int, str]:
        prompt = f"""A shopper searched for: {query_desc}

Below are products the search engine retrieved, as JSON.
For EACH product write one short, friendly sentence (max 25 words) telling the shopper why it is a good match.
- Name what it SHARES with the search (product type, colour, gender, style, occasion, brand).
- If it clearly differs (e.g. a different colour than asked), say so honestly, e.g. "a navy alternative to the olive jacket in your photo".
- Use ONLY facts present in the product JSON and the search description. Never invent materials, fits or features.
- Do not quote similarity scores. Mention the price only if the shopper gave a budget or asked for cheaper,
  or if a reference_price is given (then say how much less it costs, as a ₹ amount without decimals).

Products:
{json.dumps(products, ensure_ascii=False)}"""
        resp = self._generate(prompt, schema=_Explanations, temperature=0.2)
        try:
            data = resp.parsed if isinstance(resp.parsed, _Explanations) else _Explanations.model_validate_json(resp.text)
        except ValidationError as exc:
            raise LLMUnavailable(f"Gemini returned invalid JSON: {exc}") from exc
        valid_ids = {p["product_id"] for p in products}
        return {e.product_id: e.explanation for e in data.items if e.product_id in valid_ids}


@lru_cache
def get_llm_service() -> LLMService:
    s = get_settings()
    fallbacks = [m.strip() for m in s.gemini_fallback_models.split(",")]
    return LLMService(s.gemini_api_key.strip() if s.gemini_api_key else None, s.gemini_model, fallbacks)
