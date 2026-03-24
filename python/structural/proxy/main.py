"""
Proxy Pattern — Database Access with Lazy Loading & Caching
============================================================
Intent: Provide a surrogate or placeholder for another object to control
access to it.

Three proxy variants shown:
1. Virtual Proxy — lazy initialization (defer expensive DB operations)
2. Caching Proxy — transparently cache query results
3. Protection Proxy — access control based on user permissions

Real-world scenario: A data access layer for a multi-tenant SaaS app where
queries are expensive, results should be cached, and access is role-restricted.

Pythonic notes:
- __getattr__ can forward ALL attribute access transparently
- @property enables transparent lazy initialization
- Python's functools.lru_cache is the stdlib's built-in caching proxy
- weakref.proxy() is Python's built-in proxy utility
"""
from __future__ import annotations

import functools
import hashlib
import json
import time
from dataclasses import dataclass, field
from typing import Any


# ---------------------------------------------------------------------------
# Subject interface and Real Subject
# ---------------------------------------------------------------------------

@dataclass
class QueryResult:
    rows: list[dict[str, Any]]
    row_count: int
    query_time_ms: float
    from_cache: bool = False


class DataRepository:
    """Real Subject — the actual database access layer.

    Expensive to initialize (connection setup) and expensive to query.
    """

    def __init__(self, connection_string: str) -> None:
        print(f"  [DB] Connecting to {connection_string}...")
        time.sleep(0.05)  # simulate connection overhead
        self._conn_str = connection_string
        self._connected = True
        print(f"  [DB] Connected.")

    def find_users(self, filters: dict[str, Any] | None = None) -> QueryResult:
        start = time.perf_counter()
        time.sleep(0.02)  # simulate query
        users = [
            {"id": 1, "name": "Alice Chen", "role": "admin", "plan": "enterprise"},
            {"id": 2, "name": "Bob Smith", "role": "user",  "plan": "pro"},
            {"id": 3, "name": "Carol Wu",  "role": "user",  "plan": "free"},
        ]
        if filters:
            users = [u for u in users if all(u.get(k) == v for k, v in filters.items())]
        elapsed = (time.perf_counter() - start) * 1000
        print(f"  [DB] find_users({filters}) → {len(users)} rows in {elapsed:.1f}ms")
        return QueryResult(users, len(users), elapsed)

    def find_orders(self, user_id: int) -> QueryResult:
        start = time.perf_counter()
        time.sleep(0.03)
        orders = [
            {"id": 101, "user_id": user_id, "total": 4999, "status": "shipped"},
            {"id": 102, "user_id": user_id, "total": 1299, "status": "pending"},
        ]
        elapsed = (time.perf_counter() - start) * 1000
        print(f"  [DB] find_orders(user_id={user_id}) → {len(orders)} rows in {elapsed:.1f}ms")
        return QueryResult(orders, len(orders), elapsed)

    def get_analytics(self, period: str) -> QueryResult:
        start = time.perf_counter()
        time.sleep(0.1)  # analytics are VERY slow
        data = [{"period": period, "revenue": 125_000, "users": 3412, "orders": 891}]
        elapsed = (time.perf_counter() - start) * 1000
        print(f"  [DB] get_analytics({period!r}) → {len(data)} rows in {elapsed:.1f}ms")
        return QueryResult(data, len(data), elapsed)

    def delete_user(self, user_id: int) -> bool:
        print(f"  [DB] DELETE user {user_id}")
        return True


# ---------------------------------------------------------------------------
# Proxy 1: Virtual Proxy — lazy initialization
# ---------------------------------------------------------------------------

class LazyDataRepository:
    """Virtual Proxy: delays DB connection until first actual use.

    The heavy __init__ of DataRepository is only called when needed.
    Transparently implements the same interface.
    """

    def __init__(self, connection_string: str) -> None:
        self._conn_str = connection_string
        self._real: DataRepository | None = None  # not yet created
        print(f"  [LazyProxy] Created proxy for {connection_string} (NOT connected yet)")

    def _get_real(self) -> DataRepository:
        if self._real is None:
            print(f"  [LazyProxy] First access — initializing real repository...")
            self._real = DataRepository(self._conn_str)
        return self._real

    # Forward all methods transparently
    def find_users(self, filters: dict[str, Any] | None = None) -> QueryResult:
        return self._get_real().find_users(filters)

    def find_orders(self, user_id: int) -> QueryResult:
        return self._get_real().find_orders(user_id)

    def get_analytics(self, period: str) -> QueryResult:
        return self._get_real().get_analytics(period)

    def delete_user(self, user_id: int) -> bool:
        return self._get_real().delete_user(user_id)


# ---------------------------------------------------------------------------
# Proxy 2: Caching Proxy — transparent result caching
# ---------------------------------------------------------------------------

class CachingDataRepository:
    """Caching Proxy: wraps a real repository and caches query results.

    Uses TTL-based invalidation. Cache-aside pattern — checks cache first,
    falls back to real repo, then stores the result.
    """

    def __init__(self, real: DataRepository, ttl_seconds: float = 60.0) -> None:
        self._real = real
        self._ttl = ttl_seconds
        self._cache: dict[str, tuple[float, QueryResult]] = {}
        self._stats = {"hits": 0, "misses": 0}

    def _cache_key(self, method: str, *args: Any, **kwargs: Any) -> str:
        payload = json.dumps({"method": method, "args": args, "kwargs": kwargs}, sort_keys=True)
        return hashlib.md5(payload.encode()).hexdigest()

    def _get_cached(self, key: str) -> QueryResult | None:
        if key in self._cache:
            ts, result = self._cache[key]
            if time.time() - ts < self._ttl:
                self._stats["hits"] += 1
                print(f"  [Cache] HIT (key={key[:8]}...)")
                return QueryResult(result.rows, result.row_count, result.query_time_ms, from_cache=True)
        self._stats["misses"] += 1
        return None

    def _store(self, key: str, result: QueryResult) -> None:
        self._cache[key] = (time.time(), result)
        print(f"  [Cache] STORED (key={key[:8]}..., ttl={self._ttl}s)")

    def find_users(self, filters: dict[str, Any] | None = None) -> QueryResult:
        key = self._cache_key("find_users", filters)
        if cached := self._get_cached(key):
            return cached
        result = self._real.find_users(filters)
        self._store(key, result)
        return result

    def find_orders(self, user_id: int) -> QueryResult:
        key = self._cache_key("find_orders", user_id)
        if cached := self._get_cached(key):
            return cached
        result = self._real.find_orders(user_id)
        self._store(key, result)
        return result

    def get_analytics(self, period: str) -> QueryResult:
        # Analytics are expensive — always cache them
        key = self._cache_key("get_analytics", period)
        if cached := self._get_cached(key):
            return cached
        result = self._real.get_analytics(period)
        self._store(key, result)
        return result

    def invalidate(self, key_prefix: str | None = None) -> int:
        if key_prefix is None:
            count = len(self._cache)
            self._cache.clear()
        else:
            keys = [k for k in self._cache if k.startswith(key_prefix)]
            count = len(keys)
            for k in keys:
                del self._cache[k]
        print(f"  [Cache] Invalidated {count} entries")
        return count

    def stats(self) -> str:
        total = self._stats["hits"] + self._stats["misses"]
        hit_rate = self._stats["hits"] / total * 100 if total > 0 else 0
        return f"Cache: {len(self._cache)} entries, {hit_rate:.0f}% hit rate ({total} requests)"


# ---------------------------------------------------------------------------
# Proxy 3: Protection Proxy — access control
# ---------------------------------------------------------------------------

@dataclass
class UserSession:
    user_id: int
    role: str  # "admin", "analyst", "user"
    tenant_id: str


class ProtectedDataRepository:
    """Protection Proxy: enforces RBAC before delegating to real repository.

    Admins: all operations
    Analysts: read-only, including analytics
    Users: only their own orders
    """

    _PERMISSIONS: dict[str, set[str]] = {
        "admin":    {"find_users", "find_orders", "get_analytics", "delete_user"},
        "analyst":  {"find_users", "find_orders", "get_analytics"},
        "user":     {"find_orders"},  # own orders only
    }

    def __init__(self, real: DataRepository, session: UserSession) -> None:
        self._real = real
        self._session = session

    def _check_permission(self, operation: str) -> None:
        allowed = self._PERMISSIONS.get(self._session.role, set())
        if operation not in allowed:
            raise PermissionError(
                f"User {self._session.user_id} (role={self._session.role}) "
                f"is not authorized to perform '{operation}'"
            )
        print(f"  [AuthProxy] {self._session.role} → {operation}: ALLOWED")

    def find_users(self, filters: dict[str, Any] | None = None) -> QueryResult:
        self._check_permission("find_users")
        return self._real.find_users(filters)

    def find_orders(self, user_id: int) -> QueryResult:
        self._check_permission("find_orders")
        # Users can only see their own orders
        if self._session.role == "user" and user_id != self._session.user_id:
            raise PermissionError(f"Users can only access their own orders")
        return self._real.find_orders(user_id)

    def get_analytics(self, period: str) -> QueryResult:
        self._check_permission("get_analytics")
        return self._real.get_analytics(period)

    def delete_user(self, user_id: int) -> bool:
        self._check_permission("delete_user")
        if user_id == self._session.user_id:
            raise ValueError("Cannot delete your own account")
        return self._real.delete_user(user_id)


if __name__ == "__main__":
    print("=== Proxy Pattern: Data Repository Proxies ===\n")

    # --- Virtual Proxy (lazy initialization) ---
    print("--- 1. Virtual Proxy: Lazy Initialization ---\n")
    lazy_repo = LazyDataRepository("postgresql://db.prod/myapp")
    print("  (No DB connection yet — proxy created but real object deferred)")
    time.sleep(0.01)
    print("\n  Now making first query...")
    result = lazy_repo.find_users()
    print(f"  Got {result.row_count} users\n")

    # --- Caching Proxy ---
    print("--- 2. Caching Proxy ---\n")
    real_repo = DataRepository("postgresql://db.prod/myapp")
    cached_repo = CachingDataRepository(real_repo, ttl_seconds=30)

    print("\n  First analytics query (cache miss):")
    r1 = cached_repo.get_analytics("2024-Q1")
    print(f"  From cache: {r1.from_cache}, time: {r1.query_time_ms:.1f}ms")

    print("\n  Second analytics query (cache hit):")
    r2 = cached_repo.get_analytics("2024-Q1")
    print(f"  From cache: {r2.from_cache}, time: {r2.query_time_ms:.1f}ms")

    print("\n  Multiple order queries:")
    for uid in [1, 2, 1, 2, 1]:  # 1 and 2 repeated
        r = cached_repo.find_orders(uid)
        print(f"    user_id={uid}: cached={r.from_cache}")

    print(f"\n  {cached_repo.stats()}")

    # --- Protection Proxy ---
    print("\n--- 3. Protection Proxy: RBAC ---\n")
    base_repo = DataRepository("postgresql://db.prod/myapp")

    admin_session = UserSession(user_id=1, role="admin", tenant_id="acme")
    user_session  = UserSession(user_id=2, role="user",  tenant_id="acme")

    admin_repo = ProtectedDataRepository(base_repo, admin_session)
    user_repo  = ProtectedDataRepository(base_repo, user_session)

    print("  Admin operations:")
    admin_repo.find_users()
    admin_repo.get_analytics("2024-Q1")
    admin_repo.delete_user(3)

    print("\n  User operations (own orders — allowed):")
    user_repo.find_orders(2)  # own orders

    print("\n  User operations (other user's orders — denied):")
    try:
        user_repo.find_orders(1)
    except PermissionError as e:
        print(f"  PermissionError: {e}")

    print("\n  User trying analytics (denied):")
    try:
        user_repo.get_analytics("2024-Q1")
    except PermissionError as e:
        print(f"  PermissionError: {e}")
