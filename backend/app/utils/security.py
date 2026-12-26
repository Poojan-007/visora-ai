"""Protection for a public deployment.

1. Admin key: endpoints that change data (product create/update/delete, running
   the evaluation) require the X-Admin-Token header. If ADMIN_TOKEN is not
   configured they are disabled entirely (closed by default).
2. Rate limits, so strangers can't exhaust the Gemini quota:
   * per-IP limit on search requests (HTTP 429 when exceeded);
   * per-IP budget of Gemini calls: beyond it, searches still work but without
     AI extras (query understanding, captions, explanations);
   * global daily cap on Gemini calls across all visitors.
All limits are in-memory (one server process), which suits a single container.
"""
import hmac
import threading
import time
from collections import deque
from contextvars import ContextVar
from datetime import date

from fastapi import Header, HTTPException, Request

from app.config import get_settings

# The client IP of the request being handled (set by middleware, read by the LLM service).
current_client_ip: ContextVar[str] = ContextVar("current_client_ip", default="local")


def client_ip(request: Request) -> str:
    if get_settings().trust_forwarded_for:
        fwd = request.headers.get("x-forwarded-for")
        if fwd:
            # Use the RIGHT-most entry: it's appended by the hosting proxy in front of us.
            # Left-most entries are supplied by the client and can be spoofed to dodge limits.
            return fwd.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


def require_admin(x_admin_token: str | None = Header(None)) -> None:
    """FastAPI dependency for admin-only endpoints."""
    expected = get_settings().admin_token
    if not expected:
        raise HTTPException(403, "This action is disabled on this server (no ADMIN_TOKEN configured).")
    if not x_admin_token or not hmac.compare_digest(x_admin_token, expected):
        raise HTTPException(401, "Admin key required.")


class SlidingWindowLimiter:
    """Allow at most `limit` events per `window_s` seconds for each key."""

    def __init__(self, limit: int, window_s: float):
        self.limit, self.window_s = limit, window_s
        self._events: dict[str, deque] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            q = self._events.setdefault(key, deque())
            while q and now - q[0] > self.window_s:
                q.popleft()
            if len(q) >= self.limit:
                return False
            q.append(now)
            if len(self._events) > 50_000:  # forget idle keys so memory stays bounded
                for k in [k for k, v in self._events.items() if not v]:
                    del self._events[k]
            return True

    def retry_after(self, key: str) -> int:
        with self._lock:
            q = self._events.get(key)
            if not q:
                return 0
            return max(1, int(self.window_s - (time.monotonic() - q[0])) + 1)


class DailyBudget:
    """Global counter that resets every calendar day."""

    def __init__(self, limit: int):
        self.limit = limit
        self._day, self._used = date.today(), 0
        self._lock = threading.Lock()

    def take(self) -> bool:
        with self._lock:
            today = date.today()
            if today != self._day:
                self._day, self._used = today, 0
            if self._used >= self.limit:
                return False
            self._used += 1
            return True

    @property
    def used(self) -> int:
        return self._used


_s = get_settings()
search_limiter = SlidingWindowLimiter(_s.search_rate_limit, _s.search_rate_window_s)
llm_ip_limiter = SlidingWindowLimiter(_s.llm_calls_per_ip, _s.llm_ip_window_s)
llm_daily_budget = DailyBudget(_s.llm_daily_limit)


def llm_call_allowed() -> tuple[bool, str]:
    """Check (and consume) Gemini budget for the current visitor.
    Work outside an HTTP request (CLI scripts, the admin-started evaluation
    thread) has no visitor IP ("local") and is not limited."""
    ip = current_client_ip.get()
    if ip == "local":
        return True, ""
    if not llm_ip_limiter.allow(ip):
        return False, "per-visitor AI limit reached"
    if not llm_daily_budget.take():
        return False, "daily AI limit reached"
    return True, ""
