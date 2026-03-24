"""
Interpreter Pattern — Log Query DSL
====================================
Intent: Given a language, define a representation for its grammar along with an
interpreter that uses the representation to interpret sentences in the language.

Real-world scenario: A log aggregation system where engineers query logs using a
mini DSL: boolean expressions like `level=ERROR AND service=payment NOT status=200`.
The pattern builds an expression tree that evaluates against each log record.

Pythonic notes:
- Expression tree uses ABC with a single evaluate() method
- Python's __and__ / __or__ / __invert__ let you compose expressions with
  natural operators: (Level("ERROR") & Service("payment")) | Status("500")
- match/case dispatches on node type in the pretty-printer
- dataclasses for immutable terminal/composite nodes
- No parser included (that's a separate concern); focus is the AST eval model
"""
from __future__ import annotations

import abc
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


# ---------------------------------------------------------------------------
# Log record (the "context" being interpreted)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class LogRecord:
    timestamp: datetime
    level: str          # DEBUG, INFO, WARNING, ERROR, CRITICAL
    service: str        # microservice name
    status: int         # HTTP status code (0 if not applicable)
    message: str
    tags: dict[str, str] = field(default_factory=dict)

    def get_field(self, name: str) -> Any:
        """Field access by string name for generic comparisons."""
        match name.lower():
            case "level":   return self.level
            case "service": return self.service
            case "status":  return str(self.status)
            case "message": return self.message
            case _:         return self.tags.get(name, "")


# ---------------------------------------------------------------------------
# Abstract expression
# ---------------------------------------------------------------------------

class Expression(abc.ABC):
    """Node in the expression AST."""

    @abc.abstractmethod
    def evaluate(self, record: LogRecord) -> bool: ...

    # Operator overloading for composing expressions naturally
    def __and__(self, other: Expression) -> AndExpression:
        return AndExpression(self, other)

    def __or__(self, other: Expression) -> OrExpression:
        return OrExpression(self, other)

    def __invert__(self) -> NotExpression:
        return NotExpression(self)

    def __repr__(self) -> str:
        return self.to_str()

    @abc.abstractmethod
    def to_str(self) -> str: ...


# ---------------------------------------------------------------------------
# Terminal expressions
# ---------------------------------------------------------------------------

@dataclass
class FieldEquals(Expression):
    """field=value  (case-insensitive)"""
    field_name: str
    value: str

    def evaluate(self, record: LogRecord) -> bool:
        return record.get_field(self.field_name).lower() == self.value.lower()

    def to_str(self) -> str:
        return f"{self.field_name}={self.value!r}"


@dataclass
class FieldContains(Expression):
    """field CONTAINS substring"""
    field_name: str
    substring: str

    def evaluate(self, record: LogRecord) -> bool:
        return self.substring.lower() in record.get_field(self.field_name).lower()

    def to_str(self) -> str:
        return f"{self.field_name} CONTAINS {self.substring!r}"


@dataclass
class FieldMatches(Expression):
    """field ~ /regex/"""
    field_name: str
    pattern: str
    _compiled: re.Pattern = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._compiled = re.compile(self.pattern, re.IGNORECASE)

    def evaluate(self, record: LogRecord) -> bool:
        return bool(self._compiled.search(record.get_field(self.field_name)))

    def to_str(self) -> str:
        return f"{self.field_name} ~ /{self.pattern}/"


@dataclass
class StatusRange(Expression):
    """status between low and high (inclusive)"""
    low: int
    high: int

    def evaluate(self, record: LogRecord) -> bool:
        return self.low <= record.status <= self.high

    def to_str(self) -> str:
        return f"status IN [{self.low}..{self.high}]"


# ---------------------------------------------------------------------------
# Composite (non-terminal) expressions
# ---------------------------------------------------------------------------

@dataclass
class AndExpression(Expression):
    left: Expression
    right: Expression

    def evaluate(self, record: LogRecord) -> bool:
        return self.left.evaluate(record) and self.right.evaluate(record)

    def to_str(self) -> str:
        return f"({self.left.to_str()} AND {self.right.to_str()})"


@dataclass
class OrExpression(Expression):
    left: Expression
    right: Expression

    def evaluate(self, record: LogRecord) -> bool:
        return self.left.evaluate(record) or self.right.evaluate(record)

    def to_str(self) -> str:
        return f"({self.left.to_str()} OR {self.right.to_str()})"


@dataclass
class NotExpression(Expression):
    operand: Expression

    def evaluate(self, record: LogRecord) -> bool:
        return not self.operand.evaluate(record)

    def to_str(self) -> str:
        return f"NOT {self.operand.to_str()}"


# ---------------------------------------------------------------------------
# Query engine
# ---------------------------------------------------------------------------

class LogQueryEngine:
    """Applies an expression tree to a stream of log records."""

    def __init__(self, records: list[LogRecord]) -> None:
        self._records = records

    def query(self, expr: Expression) -> list[LogRecord]:
        return [r for r in self._records if expr.evaluate(r)]

    def count(self, expr: Expression) -> int:
        return sum(1 for r in self._records if expr.evaluate(r))


# ---------------------------------------------------------------------------
# Simple recursive-descent parser for the DSL string form
# ---------------------------------------------------------------------------

def parse(query: str) -> Expression:
    """Parse a query string into an Expression tree.

    Grammar (simplified):
        expr     = or_expr
        or_expr  = and_expr ('OR' and_expr)*
        and_expr = not_expr ('AND' not_expr)*
        not_expr = 'NOT' not_expr | atom
        atom     = '(' expr ')' | field_expr
        field_expr = FIELD ('=' | 'CONTAINS' | '~') VALUE
    """
    tokens = _tokenize(query)
    pos = [0]

    def peek() -> str | None:
        return tokens[pos[0]] if pos[0] < len(tokens) else None

    def consume() -> str:
        tok = tokens[pos[0]]
        pos[0] += 1
        return tok

    def parse_expr() -> Expression:
        return parse_or()

    def parse_or() -> Expression:
        left = parse_and()
        while peek() == "OR":
            consume()
            left = left | parse_and()
        return left

    def parse_and() -> Expression:
        left = parse_not()
        while peek() == "AND":
            consume()
            left = left & parse_not()
        return left

    def parse_not() -> Expression:
        if peek() == "NOT":
            consume()
            return ~parse_not()
        return parse_atom()

    def parse_atom() -> Expression:
        if peek() == "(":
            consume()  # (
            expr = parse_expr()
            consume()  # )
            return expr
        # field op value
        field_name = consume()
        op = consume()
        value = consume()
        match op:
            case "=":        return FieldEquals(field_name, value)
            case "CONTAINS": return FieldContains(field_name, value)
            case "~":        return FieldMatches(field_name, value)
            case _:          raise ValueError(f"Unknown operator: {op}")

    return parse_expr()


def _tokenize(query: str) -> list[str]:
    """Split query into tokens, handling quoted strings."""
    token_re = re.compile(r'"[^"]*"|\'[^\']*\'|[A-Za-z0-9_./*-]+|[=()~]')
    return [t.strip("'\"") for t in token_re.findall(query)]


# ---------------------------------------------------------------------------
# Demo
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("=== Interpreter Pattern: Log Query DSL ===\n")

    now = datetime.now()
    logs = [
        LogRecord(now, "ERROR",   "payment",     500, "Stripe charge failed: card declined",      {"region": "us-east"}),
        LogRecord(now, "INFO",    "payment",     200, "Charge successful: $49.99",                 {"region": "us-east"}),
        LogRecord(now, "ERROR",   "auth",        401, "Invalid JWT token",                         {"region": "eu-west"}),
        LogRecord(now, "WARNING", "payment",     429, "Rate limit exceeded for merchant abc123",   {"region": "us-east"}),
        LogRecord(now, "ERROR",   "inventory",   503, "Database connection timeout",               {"region": "us-east"}),
        LogRecord(now, "INFO",    "auth",        200, "User login successful: user@example.com",   {"region": "eu-west"}),
        LogRecord(now, "CRITICAL","payment",     500, "Unhandled exception in payment processor",  {"region": "us-east"}),
        LogRecord(now, "DEBUG",   "inventory",   200, "Cache hit for SKU-001",                     {"region": "ap-south"}),
        LogRecord(now, "ERROR",   "auth",        500, "Redis connection lost",                     {"region": "ap-south"}),
    ]

    engine = LogQueryEngine(logs)

    # Build expressions programmatically using operator overloading
    errors_in_payment = FieldEquals("level", "ERROR") & FieldEquals("service", "payment")
    any_500 = StatusRange(500, 599)
    auth_issues = FieldEquals("service", "auth") & ~FieldEquals("level", "INFO")
    payment_problems = (
        FieldEquals("service", "payment") &
        (FieldEquals("level", "ERROR") | FieldEquals("level", "CRITICAL"))
    )
    timeout_or_redis = FieldContains("message", "timeout") | FieldContains("message", "connection")

    queries = [
        ("ERROR logs in payment service", errors_in_payment),
        ("Any 5xx responses", any_500),
        ("Auth issues (non-INFO)", auth_issues),
        ("Payment: ERROR or CRITICAL", payment_problems),
        ("Message contains 'timeout' or 'connection'", timeout_or_redis),
    ]

    for label, expr in queries:
        results = engine.query(expr)
        print(f"Query: {label}")
        print(f"  Expression: {expr.to_str()}")
        print(f"  Matches ({len(results)}):")
        for r in results:
            print(f"    [{r.level}] {r.service} HTTP/{r.status} - {r.message[:55]}")
        print()

    # Parse from string form
    print("--- Parsing query string ---")
    parsed_expr = parse("level = ERROR AND service = payment")
    results = engine.query(parsed_expr)
    print(f"Parsed: {parsed_expr.to_str()!r}  -> {len(results)} match(es)")

    parsed_expr2 = parse("( level = ERROR OR level = CRITICAL ) AND NOT service = inventory")
    results2 = engine.query(parsed_expr2)
    print(f"Parsed: {parsed_expr2.to_str()!r}  -> {len(results2)} match(es)")
    for r in results2:
        print(f"  [{r.level}] {r.service}: {r.message[:60]}")
