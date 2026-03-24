"""
Decorator Pattern — HTTP Middleware Pipeline
============================================
Intent: Attach additional responsibilities to an object dynamically.
Decorators provide a flexible alternative to subclassing for extending
functionality.

Real-world scenario: An HTTP request handler pipeline where cross-cutting
concerns (authentication, rate limiting, caching, logging, compression)
are added as decorators without modifying the core handler.

Pythonic notes:
- Python has BUILT-IN decorator syntax (@func) — this shows both the
  GoF structural pattern AND how Python's own decorator mechanism relates
- functools.wraps preserves function metadata
- The GoF Decorator is structural (wraps objects); Python's @decorator
  wraps functions/callables. Both are shown here.
- __call__ makes decorators behave as callables
"""
from __future__ import annotations

import abc
import functools
import hashlib
import json
import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable


# ---------------------------------------------------------------------------
# Core abstractions
# ---------------------------------------------------------------------------

@dataclass
class Request:
    method: str
    path: str
    headers: dict[str, str] = field(default_factory=dict)
    body: dict[str, Any] = field(default_factory=dict)
    user_id: str | None = None


@dataclass
class Response:
    status: int
    body: Any
    headers: dict[str, str] = field(default_factory=dict)
    cached: bool = False

    def __str__(self) -> str:
        cached_str = " [CACHED]" if self.cached else ""
        return f"HTTP {self.status}{cached_str}: {str(self.body)[:80]}"


class Handler(abc.ABC):
    """Component: base interface for request handlers."""

    @abc.abstractmethod
    def handle(self, request: Request) -> Response: ...


# ---------------------------------------------------------------------------
# Concrete component — the actual business logic
# ---------------------------------------------------------------------------

class APIHandler(Handler):
    """The core handler that does real work."""

    def handle(self, request: Request) -> Response:
        # Simulate different endpoints
        match request.path:
            case "/api/users":
                return Response(200, [{"id": 1, "name": "Alice"}, {"id": 2, "name": "Bob"}])
            case "/api/products":
                return Response(200, [{"id": 1, "name": "Laptop", "price": 999}])
            case "/api/admin":
                return Response(200, {"message": "Admin panel data"})
            case _:
                return Response(404, {"error": f"Not found: {request.path}"})


# ---------------------------------------------------------------------------
# GoF Decorator wrappers — each wraps a Handler and adds behavior
# ---------------------------------------------------------------------------

class HandlerDecorator(Handler):
    """Base decorator — wraps a Handler and delegates to it."""

    def __init__(self, handler: Handler) -> None:
        self._handler = handler

    def handle(self, request: Request) -> Response:
        return self._handler.handle(request)


class LoggingDecorator(HandlerDecorator):
    """Logs every request and response with timing."""

    def handle(self, request: Request) -> Response:
        start = time.perf_counter()
        print(f"  [LOG] --> {request.method} {request.path} user={request.user_id}")
        response = self._handler.handle(request)
        elapsed_ms = (time.perf_counter() - start) * 1000
        print(f"  [LOG] <-- {response.status} ({elapsed_ms:.2f}ms)")
        return response


class AuthDecorator(HandlerDecorator):
    """Validates Bearer token before passing the request downstream."""

    _VALID_TOKENS: dict[str, str] = {
        "token-alice": "user-1",
        "token-admin": "admin-1",
    }
    _ADMIN_PATHS = {"/api/admin"}

    def handle(self, request: Request) -> Response:
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return Response(401, {"error": "Missing or invalid Authorization header"})

        token = auth.removeprefix("Bearer ").strip()
        if token not in self._VALID_TOKENS:
            return Response(403, {"error": "Invalid token"})

        user_id = self._VALID_TOKENS[token]
        request.user_id = user_id

        # Admin path protection
        if request.path in self._ADMIN_PATHS and not user_id.startswith("admin"):
            return Response(403, {"error": "Admin access required"})

        print(f"  [AUTH] Authenticated: user_id={user_id}")
        return self._handler.handle(request)


class RateLimitDecorator(HandlerDecorator):
    """Limits requests per user per minute using a token-bucket approximation."""

    def __init__(self, handler: Handler, max_per_minute: int = 60) -> None:
        super().__init__(handler)
        self._max = max_per_minute
        self._window_seconds = 60
        # {user_id: [(timestamp, count)]}
        self._buckets: dict[str, list[float]] = defaultdict(list)

    def handle(self, request: Request) -> Response:
        user_key = request.headers.get("Authorization", "anonymous")
        now = time.time()
        window_start = now - self._window_seconds

        # Remove expired timestamps
        self._buckets[user_key] = [t for t in self._buckets[user_key] if t > window_start]

        if len(self._buckets[user_key]) >= self._max:
            retry_after = int(self._buckets[user_key][0] + self._window_seconds - now)
            return Response(
                429,
                {"error": "Rate limit exceeded"},
                headers={"Retry-After": str(retry_after)},
            )

        self._buckets[user_key].append(now)
        remaining = self._max - len(self._buckets[user_key])
        print(f"  [RATE] Allowed. Remaining: {remaining}/{self._max}")
        return self._handler.handle(request)


class CachingDecorator(HandlerDecorator):
    """Caches GET responses for a configurable TTL."""

    def __init__(self, handler: Handler, ttl_seconds: float = 30.0) -> None:
        super().__init__(handler)
        self._ttl = ttl_seconds
        self._cache: dict[str, tuple[float, Response]] = {}

    def _cache_key(self, request: Request) -> str:
        key_data = f"{request.method}:{request.path}:{json.dumps(request.body, sort_keys=True)}"
        return hashlib.sha256(key_data.encode()).hexdigest()[:16]

    def handle(self, request: Request) -> Response:
        if request.method != "GET":
            return self._handler.handle(request)

        key = self._cache_key(request)
        if key in self._cache:
            ts, cached_response = self._cache[key]
            if time.time() - ts < self._ttl:
                print(f"  [CACHE] HIT (key={key})")
                return Response(
                    cached_response.status,
                    cached_response.body,
                    {**cached_response.headers, "X-Cache": "HIT"},
                    cached=True,
                )

        response = self._handler.handle(request)
        if response.status == 200:
            self._cache[key] = (time.time(), response)
            response.headers["X-Cache"] = "MISS"
            print(f"  [CACHE] STORED (key={key}, ttl={self._ttl}s)")
        return response


# ---------------------------------------------------------------------------
# Python's @decorator syntax — wrapping functions (not objects)
# This is related but different from the GoF structural Decorator
# ---------------------------------------------------------------------------

def require_json(func: Callable[..., Response]) -> Callable[..., Response]:
    """Python @decorator: validates Content-Type for POST/PUT."""
    @functools.wraps(func)
    def wrapper(handler: Any, request: Request) -> Response:
        if request.method in ("POST", "PUT"):
            content_type = request.headers.get("Content-Type", "")
            if "application/json" not in content_type:
                return Response(415, {"error": "Content-Type must be application/json"})
        return func(handler, request)
    return wrapper


def timed(func: Callable[..., Any]) -> Callable[..., Any]:
    """Python @decorator: measures and prints execution time."""
    @functools.wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        start = time.perf_counter()
        result = func(*args, **kwargs)
        print(f"  [TIMED] {func.__name__} took {(time.perf_counter()-start)*1000:.2f}ms")
        return result
    return wrapper


# ---------------------------------------------------------------------------
# Build the middleware pipeline and run requests
# ---------------------------------------------------------------------------

def build_pipeline(handler: Handler) -> Handler:
    """Compose decorators into a pipeline (innermost → outermost applied first)."""
    handler = CachingDecorator(handler, ttl_seconds=10)
    handler = RateLimitDecorator(handler, max_per_minute=5)
    handler = AuthDecorator(handler)
    handler = LoggingDecorator(handler)  # outermost — logs everything
    return handler


if __name__ == "__main__":
    print("=== Decorator Pattern: HTTP Middleware Pipeline ===\n")

    pipeline = build_pipeline(APIHandler())

    scenarios: list[tuple[str, Request]] = [
        ("Valid user request", Request(
            "GET", "/api/users",
            headers={"Authorization": "Bearer token-alice"},
        )),
        ("Cached request (same)", Request(
            "GET", "/api/users",
            headers={"Authorization": "Bearer token-alice"},
        )),
        ("Unauthorized request", Request(
            "GET", "/api/users",
            headers={},
        )),
        ("Admin access by user (forbidden)", Request(
            "GET", "/api/admin",
            headers={"Authorization": "Bearer token-alice"},
        )),
        ("Admin access by admin (allowed)", Request(
            "GET", "/api/admin",
            headers={"Authorization": "Bearer token-admin"},
        )),
    ]

    for label, request in scenarios:
        print(f"\n--- {label} ---")
        response = pipeline.handle(request)
        print(f"  Result: {response}")

    # Rate limit demo
    print("\n--- Rate limit demo (max 5/min) ---")
    for i in range(7):
        req = Request("GET", "/api/products", headers={"Authorization": "Bearer token-alice"})
        resp = pipeline.handle(req)
        print(f"  Request {i+1}: HTTP {resp.status}")

    # Python @decorator (function decorator)
    print("\n--- Python @decorator syntax (function-level) ---")

    @timed
    def expensive_operation(n: int) -> int:
        return sum(range(n))

    result = expensive_operation(1_000_000)
    print(f"  Result: {result:,}")
