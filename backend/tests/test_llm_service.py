"""LLM service behaviour, with a FAKE Gemini client (no network, no cost).

What matters: model fallback and retries, validation of structured output,
the caption cache, and the per-visitor AI budget. The fake is clearly a test
double; nothing here pretends to be a real model output.
"""
import json
import uuid
from types import SimpleNamespace

import pytest

import app.services.llm_service as llm_mod
import app.utils.security as sec
from app.models.schemas import ParsedQuery
from app.services.llm_service import LLMService, LLMUnavailable

VOCAB = {"category": ["Tshirts", "Jeans"], "colour": ["Black", "Blue"], "gender": ["Men", "Women"],
         "brand": ["Nike"], "material": ["Cotton"]}


class FakeModels:
    """Scripted responses: a list of exceptions or JSON-able payloads, consumed in order."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def generate_content(self, model, contents, config):
        self.calls.append(model)
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        text = item if isinstance(item, str) else json.dumps(item)
        return SimpleNamespace(text=text, parsed=None)


def make_service(script, models=("primary", "fallback")):
    svc = LLMService(None, models[0], list(models[1:]))
    svc.client = SimpleNamespace(models=FakeModels(script))
    return svc


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(llm_mod.time, "sleep", lambda s: None)


def test_parse_query_validates_and_drops_unknown_vocab():
    svc = make_service([{"search_text": "black tee", "category": "Tshirts", "colour": "Crimson",
                         "gender": "Men", "max_price": 1000}])
    parsed = svc.parse_query("black tee for men under 1000", VOCAB)
    assert isinstance(parsed, ParsedQuery)
    assert parsed.category == "Tshirts" and parsed.gender == "Men" and parsed.max_price == 1000
    assert parsed.colour is None  # "Crimson" is not in the catalogue vocabulary -> dropped


def test_parse_query_falls_back_to_raw_text_when_search_text_empty():
    svc = make_service([{"search_text": ""}])
    assert svc.parse_query("blue jeans", VOCAB).search_text == "blue jeans"


def test_invalid_json_raises_llm_unavailable():
    svc = make_service(["this is not json"])
    with pytest.raises(LLMUnavailable):
        svc.parse_query("anything", VOCAB)


def test_transient_error_is_retried_on_same_model():
    svc = make_service([RuntimeError("503 UNAVAILABLE"), {"search_text": "x"}])
    svc.parse_query("x", VOCAB)
    assert svc.client.models.calls == ["primary", "primary"]


def test_permanent_error_moves_to_fallback_model():
    svc = make_service([RuntimeError("404 NOT_FOUND model retired"), {"search_text": "x"}])
    svc.parse_query("x", VOCAB)
    assert svc.client.models.calls == ["primary", "fallback"]


def test_all_models_failing_raises():
    svc = make_service([RuntimeError("503"), RuntimeError("503"), RuntimeError("503"), RuntimeError("503")])
    with pytest.raises(LLMUnavailable):
        svc.parse_query("x", VOCAB)


def test_unconfigured_service_is_unavailable():
    svc = LLMService(None, "m")
    assert not svc.available
    with pytest.raises(LLMUnavailable):
        svc.parse_query("x", VOCAB)


def test_explanations_ignore_ids_that_were_not_asked_about():
    svc = make_service([{"items": [{"product_id": 1, "explanation": "ok"},
                                   {"product_id": 999, "explanation": "hallucinated id"}]}])
    out = svc.explain_results("black tee", [{"product_id": 1, "name": "Tee"}])
    assert out == {1: "ok"}


def test_caption_is_cached_by_image_hash():
    svc = make_service(["A black t-shirt with a white print."])
    data = b"fake-image-bytes-" + uuid.uuid4().bytes  # unique, so no stale cache entry
    first = svc.caption_image(data)
    second = svc.caption_image(data)  # must NOT call the model again (script is now empty)
    assert first == second == "A black t-shirt with a white print."
    assert len(svc.client.models.calls) == 1


def test_per_visitor_ai_budget_blocks_extra_calls(monkeypatch):
    monkeypatch.setattr(sec, "llm_ip_limiter", sec.SlidingWindowLimiter(limit=1, window_s=600))
    token = sec.current_client_ip.set("203.0.113.9")
    try:
        svc = make_service([{"search_text": "a"}, {"search_text": "b"}])
        svc.parse_query("a", VOCAB)
        with pytest.raises(LLMUnavailable, match="per-visitor"):
            svc.parse_query("b", VOCAB)
    finally:
        sec.current_client_ip.reset(token)


def test_daily_cap_blocks_everyone(monkeypatch):
    monkeypatch.setattr(sec, "llm_daily_budget", sec.DailyBudget(limit=0))
    token = sec.current_client_ip.set("198.51.100.1")
    try:
        with pytest.raises(LLMUnavailable, match="daily"):
            make_service([{"search_text": "a"}]).parse_query("a", VOCAB)
    finally:
        sec.current_client_ip.reset(token)


def test_cli_and_admin_work_is_not_rate_limited(monkeypatch):
    monkeypatch.setattr(sec, "llm_ip_limiter", sec.SlidingWindowLimiter(limit=0, window_s=600))
    # no HTTP request -> client ip "local" -> exempt
    assert make_service([{"search_text": "a"}]).parse_query("a", VOCAB).search_text == "a"


# ---------- hard time caps ----------
def test_slow_gemini_call_is_cut_off():
    import time as _time

    from app.services.llm_service import with_timeout

    import threading

    def slow():  # Event.wait, not time.sleep: the autouse fixture turns sleep into a no-op
        threading.Event().wait(2)
        return "too late"

    t = _time.perf_counter()
    with pytest.raises(LLMUnavailable, match="timed out"):
        with_timeout(slow, 0.2)
    assert _time.perf_counter() - t < 1.0  # we did not wait for the slow call


def test_time_capped_calls_still_respect_visitor_limits(monkeypatch):
    """The visitor's IP must travel into the worker thread, or per-visitor AI limits
    would silently stop applying to time-capped calls."""
    from app.services.llm_service import with_timeout

    monkeypatch.setattr(sec, "llm_ip_limiter", sec.SlidingWindowLimiter(limit=1, window_s=600))
    token = sec.current_client_ip.set("203.0.113.77")
    try:
        svc = make_service([{"search_text": "a"}, {"search_text": "b"}])
        with_timeout(svc.parse_query, 5, "a", VOCAB)
        with pytest.raises(LLMUnavailable, match="per-visitor"):
            with_timeout(svc.parse_query, 5, "b", VOCAB)
    finally:
        sec.current_client_ip.reset(token)


def test_search_continues_without_ai_when_gemini_is_slow(client, indexed, monkeypatch):
    """End to end: if query understanding overruns its cap, results still come back fast."""
    import time as _time

    from app.config import get_settings
    from app.services.llm_service import get_llm_service

    llm = get_llm_service()
    if not llm.available:
        pytest.skip("Gemini not configured")
    monkeypatch.setattr(get_settings(), "llm_parse_timeout_s", 0.3)
    import threading

    monkeypatch.setattr(llm, "parse_query", lambda *a, **k: threading.Event().wait(3))
    t = _time.perf_counter()
    r = client.post("/api/search/text", json={"query": "black jeans for men"},
                    headers={"X-Forwarded-For": "198.51.100.200"})
    assert r.status_code == 200 and len(r.json()["results"]) == 10
    assert _time.perf_counter() - t < 2.0
    assert any("timed out" in n for n in r.json()["notes"])
