"""
Builder Pattern — HTTP Request Builder / SQL Query Builder
==========================================================
Intent: Separate the construction of a complex object from its representation,
allowing the same construction process to create different representations.

Real-world scenario: Building complex SQL queries or HTTP requests where many
optional parts exist. The builder prevents "telescoping constructors" and makes
the construction readable and type-safe.

Pythonic notes:
- Method chaining (fluent interface) is idiomatic Python for builders
- __slots__ reduces memory overhead for frequently created objects
- Dataclass + builder is a common pattern for immutable final products
- Python's keyword arguments already solve some builder use cases,
  but builders shine when construction has ORDER or VALIDATION concerns
"""
from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Any, Self


# ---------------------------------------------------------------------------
# SQL Query Builder
# ---------------------------------------------------------------------------

class OrderDirection(enum.StrEnum):
    ASC = "ASC"
    DESC = "DESC"


class JoinType(enum.StrEnum):
    INNER = "INNER JOIN"
    LEFT = "LEFT JOIN"
    RIGHT = "RIGHT JOIN"
    FULL = "FULL OUTER JOIN"


@dataclass(frozen=True)
class CompiledQuery:
    """Immutable final product of the builder."""
    sql: str
    parameters: tuple[Any, ...]

    def __str__(self) -> str:
        return f"SQL: {self.sql}\nParams: {self.parameters}"


@dataclass
class _JoinClause:
    join_type: JoinType
    table: str
    condition: str


class SQLQueryBuilder:
    """Fluent SQL SELECT query builder with parameterized queries.

    Prevents SQL injection by keeping values separate from the query string.
    Raises ValueError at build() time for invalid combinations.
    """

    def __init__(self) -> None:
        self._table: str = ""
        self._columns: list[str] = []
        self._joins: list[_JoinClause] = []
        self._conditions: list[str] = []
        self._params: list[Any] = []
        self._group_by: list[str] = []
        self._having: list[str] = []
        self._order_by: list[tuple[str, OrderDirection]] = []
        self._limit: int | None = None
        self._offset: int | None = None
        self._distinct: bool = False

    def from_table(self, table: str, alias: str = "") -> Self:
        """Set the primary table. Supports alias."""
        self._table = f"{table} {alias}".strip()
        return self

    def select(self, *columns: str) -> Self:
        """Add columns to SELECT. Call multiple times to accumulate."""
        self._columns.extend(columns)
        return self

    def distinct(self) -> Self:
        self._distinct = True
        return self

    def join(self, table: str, on: str, join_type: JoinType = JoinType.INNER) -> Self:
        self._joins.append(_JoinClause(join_type, table, on))
        return self

    def where(self, condition: str, *params: Any) -> Self:
        """Add a WHERE condition. Use %s placeholders for params."""
        self._conditions.append(condition)
        self._params.extend(params)
        return self

    def group_by(self, *columns: str) -> Self:
        self._group_by.extend(columns)
        return self

    def having(self, condition: str) -> Self:
        self._having.append(condition)
        return self

    def order_by(self, column: str, direction: OrderDirection = OrderDirection.ASC) -> Self:
        self._order_by.append((column, direction))
        return self

    def limit(self, n: int) -> Self:
        if n < 1:
            raise ValueError("LIMIT must be positive")
        self._limit = n
        return self

    def offset(self, n: int) -> Self:
        if n < 0:
            raise ValueError("OFFSET must be non-negative")
        self._offset = n
        return self

    def build(self) -> CompiledQuery:
        """Validate and compile the query."""
        if not self._table:
            raise ValueError("from_table() is required")

        parts: list[str] = []

        # SELECT
        cols = ", ".join(self._columns) if self._columns else "*"
        distinct = "DISTINCT " if self._distinct else ""
        parts.append(f"SELECT {distinct}{cols}")

        # FROM
        parts.append(f"FROM {self._table}")

        # JOINs
        for j in self._joins:
            parts.append(f"{j.join_type} {j.table} ON {j.condition}")

        # WHERE
        if self._conditions:
            parts.append("WHERE " + " AND ".join(self._conditions))

        # GROUP BY
        if self._group_by:
            parts.append("GROUP BY " + ", ".join(self._group_by))

        # HAVING
        if self._having:
            if not self._group_by:
                raise ValueError("HAVING requires GROUP BY")
            parts.append("HAVING " + " AND ".join(self._having))

        # ORDER BY
        if self._order_by:
            clauses = [f"{col} {direction}" for col, direction in self._order_by]
            parts.append("ORDER BY " + ", ".join(clauses))

        # LIMIT / OFFSET
        if self._limit is not None:
            parts.append(f"LIMIT {self._limit}")
        if self._offset is not None:
            parts.append(f"OFFSET {self._offset}")

        return CompiledQuery(
            sql="\n  ".join(parts),
            parameters=tuple(self._params),
        )


# ---------------------------------------------------------------------------
# HTTP Request Builder
# ---------------------------------------------------------------------------

class HTTPMethod(enum.StrEnum):
    GET = "GET"
    POST = "POST"
    PUT = "PUT"
    PATCH = "PATCH"
    DELETE = "DELETE"


@dataclass(frozen=True)
class HTTPRequest:
    """Immutable HTTP request object."""
    method: HTTPMethod
    url: str
    headers: dict[str, str]
    params: dict[str, str]
    body: Any
    timeout_seconds: float
    retries: int

    def summary(self) -> str:
        lines = [f"{self.method} {self.url}"]
        if self.params:
            q = "&".join(f"{k}={v}" for k, v in self.params.items())
            lines[0] += f"?{q}"
        for k, v in self.headers.items():
            lines.append(f"  {k}: {v}")
        if self.body:
            lines.append(f"  Body: {str(self.body)[:80]}")
        lines.append(f"  Timeout: {self.timeout_seconds}s, Retries: {self.retries}")
        return "\n".join(lines)


class HTTPRequestBuilder:
    """Fluent HTTP request builder with sensible defaults."""

    def __init__(self) -> None:
        self._method = HTTPMethod.GET
        self._url = ""
        self._headers: dict[str, str] = {"Accept": "application/json"}
        self._params: dict[str, str] = {}
        self._body: Any = None
        self._timeout = 30.0
        self._retries = 0

    def get(self, url: str) -> Self:
        self._method = HTTPMethod.GET
        self._url = url
        return self

    def post(self, url: str) -> Self:
        self._method = HTTPMethod.POST
        self._url = url
        return self

    def put(self, url: str) -> Self:
        self._method = HTTPMethod.PUT
        self._url = url
        return self

    def with_header(self, key: str, value: str) -> Self:
        self._headers[key] = value
        return self

    def with_bearer_token(self, token: str) -> Self:
        return self.with_header("Authorization", f"Bearer {token}")

    def with_param(self, key: str, value: str) -> Self:
        self._params[key] = value
        return self

    def with_json_body(self, data: Any) -> Self:
        self._body = data
        self._headers["Content-Type"] = "application/json"
        return self

    def timeout(self, seconds: float) -> Self:
        self._timeout = seconds
        return self

    def with_retries(self, n: int) -> Self:
        self._retries = n
        return self

    def build(self) -> HTTPRequest:
        if not self._url:
            raise ValueError("URL is required")
        if self._body and self._method == HTTPMethod.GET:
            raise ValueError("GET requests cannot have a body")
        return HTTPRequest(
            method=self._method,
            url=self._url,
            headers=dict(self._headers),
            params=dict(self._params),
            body=self._body,
            timeout_seconds=self._timeout,
            retries=self._retries,
        )


if __name__ == "__main__":
    print("=== Builder Pattern: SQL Query Builder & HTTP Request Builder ===\n")

    # --- SQL Query Builder ---
    print("--- SQL Query Builder ---\n")

    # Complex analytics query
    query = (
        SQLQueryBuilder()
        .from_table("orders", "o")
        .select("u.email", "COUNT(o.id) AS order_count", "SUM(o.total) AS revenue")
        .join("users u", "u.id = o.user_id")
        .join("order_items oi", "oi.order_id = o.id", JoinType.LEFT)
        .where("o.status = %s", "completed")
        .where("o.created_at >= %s", "2024-01-01")
        .group_by("u.email")
        .having("SUM(o.total) > 1000")
        .order_by("revenue", OrderDirection.DESC)
        .limit(25)
        .build()
    )
    print(query)

    print()

    # Simple paginated query
    page, page_size = 3, 10
    paginated = (
        SQLQueryBuilder()
        .from_table("products")
        .select("id", "name", "price", "stock")
        .where("category = %s", "electronics")
        .where("price BETWEEN %s AND %s", 100, 1000)
        .order_by("price")
        .limit(page_size)
        .offset((page - 1) * page_size)
        .build()
    )
    print(paginated)

    # --- HTTP Request Builder ---
    print("\n--- HTTP Request Builder ---\n")

    api_request = (
        HTTPRequestBuilder()
        .post("https://api.payments.io/v2/charges")
        .with_bearer_token("sk_live_abc123")
        .with_header("Idempotency-Key", "order-789-charge")
        .with_json_body({"amount": 4999, "currency": "USD", "customer_id": "cus_xyz"})
        .timeout(10.0)
        .with_retries(3)
        .build()
    )
    print(api_request.summary())

    print()

    search_request = (
        HTTPRequestBuilder()
        .get("https://api.products.io/v1/search")
        .with_param("q", "laptop")
        .with_param("category", "electronics")
        .with_param("min_price", "500")
        .with_param("sort", "relevance")
        .with_bearer_token("user-token-456")
        .timeout(5.0)
        .build()
    )
    print(search_request.summary())
