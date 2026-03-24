"""
Strategy Pattern — Pluggable Sorting & Payment Processing
==========================================================
Intent: Define a family of algorithms, encapsulate each one, and make them
interchangeable. Strategy lets the algorithm vary independently from clients
that use it.

Real-world scenario: Two domains —
1. A data report system that can sort results by different criteria (price,
   name, rating, distance) with the strategy swappable at runtime.
2. A checkout system that accepts multiple payment methods (credit card,
   PayPal, crypto) each with different processing logic and fee structures.

Pythonic notes:
- typing.Protocol is preferred over ABC for strategy interfaces — any callable
  or object with the right signature works without explicit inheritance
- Callable[[args], result] works as a strategy when logic is a single function
- functools.partial and lambdas create lightweight one-off strategies
- Python's key= parameter on sorted() is the canonical built-in strategy pattern
- Decorator @register pattern for self-registering strategies shown in Part 2
"""
from __future__ import annotations

import functools
import math
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from typing import Callable, Protocol


# ===========================================================================
# Part 1: Sorting Strategies for Product Search Results
# ===========================================================================

@dataclass
class Product:
    id: str
    name: str
    price_cents: int
    rating: float       # 0.0 – 5.0
    review_count: int
    distance_km: float  # distance from user's location

    @property
    def price_dollars(self) -> float:
        return self.price_cents / 100

    def __str__(self) -> str:
        return (
            f"{self.name:<25} ${self.price_dollars:>7.2f}  "
            f"rating={self.rating:.1f}({self.review_count})  "
            f"dist={self.distance_km:.1f}km"
        )


# Protocol — any callable with this signature is a valid sort strategy
class SortStrategy(Protocol):
    def __call__(self, products: list[Product]) -> list[Product]: ...


# Concrete strategies as functions (simplest Pythonic form)

def sort_by_price_asc(products: list[Product]) -> list[Product]:
    return sorted(products, key=lambda p: p.price_cents)

def sort_by_price_desc(products: list[Product]) -> list[Product]:
    return sorted(products, key=lambda p: -p.price_cents)

def sort_by_rating(products: list[Product]) -> list[Product]:
    """Sort by Bayesian-adjusted rating (penalises low review counts)."""
    C, m = 4.0, 10  # C = global average, m = minimum review threshold
    def bayesian_rating(p: Product) -> float:
        return (p.review_count * p.rating + m * C) / (p.review_count + m)
    return sorted(products, key=bayesian_rating, reverse=True)

def sort_by_distance(products: list[Product]) -> list[Product]:
    return sorted(products, key=lambda p: p.distance_km)


def sort_by_relevance(products: list[Product]) -> list[Product]:
    """Composite scoring: price (40%) + rating (40%) + proximity (20%)."""
    if not products:
        return []
    max_price = max(p.price_cents for p in products) or 1
    max_dist  = max(p.distance_km for p in products) or 1

    def score(p: Product) -> float:
        price_score   = 1.0 - (p.price_cents / max_price)   # lower = better
        rating_score  = p.rating / 5.0
        prox_score    = 1.0 - (p.distance_km / max_dist)    # closer = better
        return 0.40 * price_score + 0.40 * rating_score + 0.20 * prox_score

    return sorted(products, key=score, reverse=True)


class ProductSearchEngine:
    """Context: uses an interchangeable sort strategy."""

    def __init__(self, strategy: SortStrategy = sort_by_relevance) -> None:
        self._strategy = strategy

    def set_strategy(self, strategy: SortStrategy) -> None:
        self._strategy = strategy

    def search(self, products: list[Product], query: str = "") -> list[Product]:
        # In a real system: filter by query here
        return self._strategy(list(products))


# ===========================================================================
# Part 2: Payment Processing Strategies
# ===========================================================================

@dataclass
class Cart:
    items: list[dict]
    subtotal_cents: int
    currency: str = "USD"

    @property
    def subtotal_dollars(self) -> float:
        return self.subtotal_cents / 100


@dataclass
class PaymentResult:
    success: bool
    transaction_id: str
    amount_charged_cents: int
    fee_cents: int
    provider: str
    message: str = ""

    @property
    def total_cents(self) -> int:
        return self.amount_charged_cents

    def __str__(self) -> str:
        status = "OK" if self.success else "FAIL"
        return (
            f"[{status}] {self.provider} | txn={self.transaction_id} | "
            f"charged=${self.amount_charged_cents/100:.2f} "
            f"(fee=${self.fee_cents/100:.2f}) | {self.message}"
        )


class PaymentStrategy(Protocol):
    def process(self, cart: Cart, **kwargs) -> PaymentResult: ...
    def calculate_fee(self, amount_cents: int) -> int: ...


# Strategy registry — self-registering via class decorator
_PAYMENT_REGISTRY: dict[str, PaymentStrategy] = {}

def payment_provider(name: str):
    """Class decorator that auto-registers a payment strategy."""
    def decorator(cls):
        _PAYMENT_REGISTRY[name] = cls()
        return cls
    return decorator


@payment_provider("credit_card")
class CreditCardStrategy:
    """Stripe-style credit card processing: 2.9% + 30¢ per transaction."""

    FEE_RATE = Decimal("0.029")
    FIXED_FEE_CENTS = 30

    def calculate_fee(self, amount_cents: int) -> int:
        variable = int((Decimal(amount_cents) * self.FEE_RATE).to_integral_value(ROUND_HALF_UP))
        return variable + self.FIXED_FEE_CENTS

    def process(self, cart: Cart, *, card_token: str = "tok_test", **kwargs) -> PaymentResult:
        fee = self.calculate_fee(cart.subtotal_cents)
        # Simulate: token ending in "fail" is declined
        if card_token.endswith("fail"):
            return PaymentResult(False, "N/A", 0, 0, "Stripe", "Card declined by issuing bank")
        txn_id = f"ch_{abs(hash(card_token + str(cart.subtotal_cents))) % 10**12:012d}"
        return PaymentResult(True, txn_id, cart.subtotal_cents, fee, "Stripe",
                             f"Card charged via token {card_token[:8]}…")


@payment_provider("paypal")
class PayPalStrategy:
    """PayPal: 3.49% + fixed fee."""

    FEE_RATE = Decimal("0.0349")
    FIXED_FEE_CENTS = 49

    def calculate_fee(self, amount_cents: int) -> int:
        variable = int((Decimal(amount_cents) * self.FEE_RATE).to_integral_value(ROUND_HALF_UP))
        return variable + self.FIXED_FEE_CENTS

    def process(self, cart: Cart, *, paypal_email: str = "user@paypal.com", **kwargs) -> PaymentResult:
        fee = self.calculate_fee(cart.subtotal_cents)
        txn_id = f"PAY-{abs(hash(paypal_email)) % 10**14:014d}"
        return PaymentResult(True, txn_id, cart.subtotal_cents, fee, "PayPal",
                             f"Charged PayPal account {paypal_email}")


@payment_provider("crypto")
class CryptoStrategy:
    """On-chain crypto: flat 0.5% fee, but requires confirmation simulation."""

    FEE_RATE = Decimal("0.005")

    def calculate_fee(self, amount_cents: int) -> int:
        return int((Decimal(amount_cents) * self.FEE_RATE).to_integral_value(ROUND_HALF_UP))

    def process(self, cart: Cart, *, wallet_address: str = "0xABC", **kwargs) -> PaymentResult:
        fee = self.calculate_fee(cart.subtotal_cents)
        txn_id = f"0x{abs(hash(wallet_address + str(cart.subtotal_cents))):016x}"
        return PaymentResult(True, txn_id, cart.subtotal_cents, fee, "Crypto",
                             f"On-chain payment to {wallet_address[:10]}…")


class Checkout:
    """Context that delegates payment to a pluggable strategy."""

    def __init__(self) -> None:
        self._strategy: PaymentStrategy | None = None

    def select_provider(self, name: str) -> None:
        if name not in _PAYMENT_REGISTRY:
            raise ValueError(f"Unknown payment provider {name!r}. Available: {list(_PAYMENT_REGISTRY)}")
        self._strategy = _PAYMENT_REGISTRY[name]
        print(f"  Selected payment provider: {name}")

    def pay(self, cart: Cart, **kwargs) -> PaymentResult:
        if self._strategy is None:
            raise ValueError("No payment strategy selected")
        result = self._strategy.process(cart, **kwargs)
        return result

    def fee_for(self, provider: str, amount_cents: int) -> int:
        return _PAYMENT_REGISTRY[provider].calculate_fee(amount_cents)


# ===========================================================================
# Demo
# ===========================================================================

if __name__ == "__main__":
    print("=== Strategy Pattern: Sorting & Payment Processing ===\n")

    # --- Part 1: Sorting ---
    print("--- Product Sort Strategies ---\n")

    products = [
        Product("p1", "Wireless Headphones",    8999, 4.2, 312,  5.2),
        Product("p2", "Gaming Mouse",           4999, 4.7,  87,  1.1),
        Product("p3", "USB-C Hub (7-port)",     2499, 3.9, 556,  8.7),
        Product("p4", "Mechanical Keyboard",   11999, 4.5, 203,  3.4),
        Product("p5", "Webcam 4K",              6999, 4.1,  42, 12.0),
        Product("p6", "Mouse Pad XL",            999, 4.8, 891,  0.5),
    ]

    engine = ProductSearchEngine()
    strategies: list[tuple[str, SortStrategy]] = [
        ("Price (low to high)", sort_by_price_asc),
        ("Price (high to low)", sort_by_price_desc),
        ("Rating (Bayesian)",   sort_by_rating),
        ("Distance",            sort_by_distance),
        ("Relevance (composite)", sort_by_relevance),
    ]

    for label, strategy in strategies:
        engine.set_strategy(strategy)
        ranked = engine.search(products)
        print(f"  Sort: {label}")
        for rank, p in enumerate(ranked, 1):
            print(f"    {rank}. {p}")
        print()

    # Inline lambda strategy — no class needed
    engine.set_strategy(lambda ps: sorted(ps, key=lambda p: -p.review_count))
    print("  Sort: Most reviewed first")
    for p in engine.search(products):
        print(f"    {p.name:<25} reviews={p.review_count}")

    # functools.partial for configurable strategies
    def sort_by_score(products: list[Product], price_w: float, rating_w: float) -> list[Product]:
        return sorted(products, key=lambda p: rating_w * p.rating - price_w * (p.price_cents / 10000), reverse=True)

    budget_strategy = functools.partial(sort_by_score, price_w=0.8, rating_w=0.2)
    premium_strategy = functools.partial(sort_by_score, price_w=0.1, rating_w=0.9)

    print("\n  Sort: Budget (price-heavy)")
    for p in budget_strategy(products):
        print(f"    {p.name:<25} ${p.price_dollars:.2f}")

    # --- Part 2: Payment ---
    print("\n--- Checkout Payment Strategies ---\n")
    cart = Cart(
        items=[{"sku": "p1", "qty": 1}, {"sku": "p4", "qty": 1}],
        subtotal_cents=20998,
    )
    print(f"  Cart total: ${cart.subtotal_dollars:.2f}")
    print(f"  Available providers: {list(_PAYMENT_REGISTRY)}\n")

    checkout = Checkout()

    # Credit card — success
    checkout.select_provider("credit_card")
    result = checkout.pay(cart, card_token="tok_visa_4242")
    print(f"  {result}\n")

    # Credit card — declined
    checkout.select_provider("credit_card")
    result = checkout.pay(cart, card_token="tok_fail")
    print(f"  {result}\n")

    # PayPal
    checkout.select_provider("paypal")
    result = checkout.pay(cart, paypal_email="alice@example.com")
    print(f"  {result}\n")

    # Crypto
    checkout.select_provider("crypto")
    result = checkout.pay(cart, wallet_address="0xDeadBeef1234567890")
    print(f"  {result}\n")

    # Fee comparison
    print("  Fee comparison for $209.98:")
    for name in _PAYMENT_REGISTRY:
        fee = checkout.fee_for(name, cart.subtotal_cents)
        print(f"    {name:<15}  fee=${fee/100:.2f}")
