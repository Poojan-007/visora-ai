"""Unit tests for the public-deployment protections."""
from app.utils.security import DailyBudget, SlidingWindowLimiter


def test_sliding_window_blocks_after_limit_per_key():
    lim = SlidingWindowLimiter(limit=3, window_s=60)
    assert [lim.allow("a") for _ in range(4)] == [True, True, True, False]
    assert lim.allow("b")  # other visitors unaffected
    assert lim.retry_after("a") > 0


def test_sliding_window_recovers(monkeypatch):
    import app.utils.security as sec

    now = [1000.0]
    monkeypatch.setattr(sec.time, "monotonic", lambda: now[0])
    lim = SlidingWindowLimiter(limit=1, window_s=10)
    assert lim.allow("x") and not lim.allow("x")
    now[0] += 11
    assert lim.allow("x")


def test_daily_budget_caps_total():
    b = DailyBudget(limit=2)
    assert [b.take(), b.take(), b.take()] == [True, True, False]


def test_search_rate_limit_returns_429(client, monkeypatch):
    import app.main as main_mod

    monkeypatch.setattr(main_mod, "search_limiter", SlidingWindowLimiter(limit=1, window_s=60))
    body = {"query": "red dress", "use_llm": False}
    first = client.post("/api/search/text", json=body)
    second = client.post("/api/search/text", json=body)
    assert first.status_code == 200
    assert second.status_code == 429 and "Retry-After" in second.headers


def test_client_ip_ignores_spoofed_forwarded_for():
    from starlette.requests import Request

    from app.utils.security import client_ip

    scope = {"type": "http", "headers": [(b"x-forwarded-for", b"1.2.3.4, 203.0.113.7")], "client": ("10.0.0.1", 1)}
    assert client_ip(Request(scope)) == "203.0.113.7"  # the proxy-added (right-most) address
