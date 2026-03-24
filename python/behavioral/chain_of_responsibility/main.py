"""
Chain of Responsibility Pattern — Request Processing Pipeline
=============================================================
Intent: Avoid coupling the sender of a request to its receiver by giving more
than one object a chance to handle the request. Chain the receiving objects and
pass the request along until an object handles it.

Real-world scenario: An e-commerce order processing pipeline where each handler
checks something different (inventory, fraud, payment, fulfillment) and can
either handle the request or pass it along the chain.

Pythonic notes:
- Generator-based chain using yield from
- Handlers linked via __or__ operator overloading (pipe syntax)
- Can also be done with a simple list of callables
"""
from __future__ import annotations

import abc
import random
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------

@dataclass
class Order:
    order_id: str
    user_id: str
    items: list[dict]
    total_cents: int
    payment_token: str
    shipping_address: str
    is_guest: bool = False
    user_history_days: int = 365
    country_code: str = "US"

    @property
    def total_dollars(self) -> float:
        return self.total_cents / 100


@dataclass
class ProcessingContext:
    """Mutable context that flows through the chain, accumulating state."""
    order: Order
    approved: bool = True
    rejection_reason: str = ""
    fraud_score: float = 0.0
    applied_discounts: list[str] = field(default_factory=list)
    notifications_sent: list[str] = field(default_factory=list)
    log: list[str] = field(default_factory=list)

    def reject(self, reason: str) -> None:
        self.approved = False
        self.rejection_reason = reason

    def add_log(self, handler: str, message: str) -> None:
        self.log.append(f"[{handler}] {message}")


# ---------------------------------------------------------------------------
# Handler base class
# ---------------------------------------------------------------------------

class OrderHandler(abc.ABC):
    """Abstract handler with optional next-handler linking."""

    def __init__(self) -> None:
        self._next: OrderHandler | None = None

    def set_next(self, handler: OrderHandler) -> OrderHandler:
        self._next = handler
        return handler  # return next to allow chaining

    def __or__(self, other: OrderHandler) -> OrderHandler:
        """Pipe operator: handler1 | handler2 | handler3."""
        self.set_next(other)
        return other

    def handle(self, ctx: ProcessingContext) -> None:
        """Process the request, then pass to next handler if still approved."""
        self.process(ctx)
        if self._next and ctx.approved:
            self._next.handle(ctx)

    @abc.abstractmethod
    def process(self, ctx: ProcessingContext) -> None: ...

    @property
    def name(self) -> str:
        return type(self).__name__.removesuffix("Handler")


# ---------------------------------------------------------------------------
# Concrete handlers
# ---------------------------------------------------------------------------

class InventoryCheckHandler(OrderHandler):
    """Verifies all ordered items are in stock."""

    # Simulated inventory (SKU → available quantity)
    _INVENTORY: dict[str, int] = {
        "SKU-001": 100, "SKU-002": 5, "SKU-003": 0, "SKU-004": 50,
    }

    def process(self, ctx: ProcessingContext) -> None:
        for item in ctx.order.items:
            sku = item.get("sku", "SKU-001")
            qty = item.get("quantity", 1)
            available = self._INVENTORY.get(sku, 0)
            if available < qty:
                ctx.reject(f"Item {sku} out of stock (need {qty}, have {available})")
                ctx.add_log(self.name, f"BLOCKED: {ctx.rejection_reason}")
                return
        ctx.add_log(self.name, f"OK: All {len(ctx.order.items)} item(s) in stock")


class FraudDetectionHandler(OrderHandler):
    """ML-based fraud scoring. Blocks high-risk orders."""

    HIGH_RISK_THRESHOLD = 0.80
    REVIEW_THRESHOLD = 0.50
    HIGH_RISK_COUNTRIES = {"NG", "RU", "KP"}

    def _compute_fraud_score(self, order: Order) -> float:
        score = 0.0
        if order.total_cents > 100_000:   score += 0.30  # high value
        if order.is_guest:                score += 0.20  # no account history
        if order.user_history_days < 7:   score += 0.25  # new account
        if order.country_code in self.HIGH_RISK_COUNTRIES: score += 0.40
        return min(score, 1.0)

    def process(self, ctx: ProcessingContext) -> None:
        ctx.fraud_score = self._compute_fraud_score(ctx.order)
        if ctx.fraud_score >= self.HIGH_RISK_THRESHOLD:
            ctx.reject(f"Fraud risk too high (score={ctx.fraud_score:.2f})")
            ctx.add_log(self.name, f"BLOCKED: fraud score {ctx.fraud_score:.2f}")
        elif ctx.fraud_score >= self.REVIEW_THRESHOLD:
            ctx.add_log(self.name, f"WARNING: elevated fraud score {ctx.fraud_score:.2f}, flagged for review")
        else:
            ctx.add_log(self.name, f"OK: fraud score {ctx.fraud_score:.2f}")


class DiscountHandler(OrderHandler):
    """Applies eligible discounts based on order characteristics."""

    def process(self, ctx: ProcessingContext) -> None:
        discounts = []
        if ctx.order.total_cents >= 10_000:
            discounts.append("10% order discount (>$100)")
        if not ctx.order.is_guest and ctx.order.user_history_days > 365:
            discounts.append("5% loyalty discount (1yr+)")
        ctx.applied_discounts = discounts
        if discounts:
            ctx.add_log(self.name, f"Applied: {', '.join(discounts)}")
        else:
            ctx.add_log(self.name, "No discounts applicable")


class PaymentHandler(OrderHandler):
    """Charges the payment token."""

    def process(self, ctx: ProcessingContext) -> None:
        # Simulate payment gateway call
        if ctx.order.payment_token == "declined_card":
            ctx.reject("Payment declined by issuing bank")
            ctx.add_log(self.name, f"BLOCKED: {ctx.rejection_reason}")
            return
        charge_id = f"ch_{abs(hash(ctx.order.payment_token)) % 10**10:010d}"
        ctx.add_log(self.name, f"OK: Charged ${ctx.order.total_dollars:.2f} → {charge_id}")


class FulfillmentHandler(OrderHandler):
    """Creates warehouse pick list and schedules shipping."""

    def process(self, ctx: ProcessingContext) -> None:
        warehouse_ticket = f"WH-{ctx.order.order_id[-6:].upper()}"
        ctx.add_log(self.name, f"OK: Warehouse ticket {warehouse_ticket} created")


class NotificationHandler(OrderHandler):
    """Sends order confirmation to customer."""

    def process(self, ctx: ProcessingContext) -> None:
        if ctx.approved:
            ctx.notifications_sent.append(f"email:order_confirmed:{ctx.order.order_id}")
            ctx.notifications_sent.append(f"sms:shipping_eta:{ctx.order.order_id}")
        else:
            ctx.notifications_sent.append(f"email:order_rejected:{ctx.order.order_id}")
        ctx.add_log(self.name, f"Sent: {ctx.notifications_sent}")


# ---------------------------------------------------------------------------
# Alternative: functional pipeline using callables
# ---------------------------------------------------------------------------

HandlerFn = Callable[[ProcessingContext], None]

def functional_pipeline(*handlers: HandlerFn) -> Callable[[ProcessingContext], None]:
    """Compose handlers as simple functions instead of classes."""
    def run(ctx: ProcessingContext) -> None:
        for handler in handlers:
            if not ctx.approved:
                break
            handler(ctx)
    return run


def check_address(ctx: ProcessingContext) -> None:
    if not ctx.order.shipping_address:
        ctx.reject("No shipping address provided")


if __name__ == "__main__":
    print("=== Chain of Responsibility: Order Processing Pipeline ===\n")

    # Build chain using pipe operator
    inventory = InventoryCheckHandler()
    fraud = FraudDetectionHandler()
    discount = DiscountHandler()
    payment = PaymentHandler()
    fulfillment = FulfillmentHandler()
    notification = NotificationHandler()

    # inventory | fraud | discount | payment | fulfillment | notification
    # Each handler links to the next
    inventory | fraud | discount | payment | fulfillment | notification

    def process_order(order: Order, label: str) -> None:
        ctx = ProcessingContext(order=order)
        print(f"\n--- {label} ---")
        inventory.handle(ctx)  # start from head of chain
        print(f"Approved: {ctx.approved}")
        if not ctx.approved:
            print(f"Reason: {ctx.rejection_reason}")
        for entry in ctx.log:
            print(f"  {entry}")
        if ctx.applied_discounts:
            print(f"Discounts: {ctx.applied_discounts}")

    # Scenario 1: Normal order — goes through full chain
    process_order(
        Order("ORD-001", "user-123", [{"sku": "SKU-001", "quantity": 2}],
              15_000, "valid_card", "123 Main St, NY", user_history_days=400),
        "Normal order (full chain)",
    )

    # Scenario 2: Out of stock — blocked at first handler
    process_order(
        Order("ORD-002", "user-456", [{"sku": "SKU-003", "quantity": 1}],
              5_000, "valid_card", "456 Oak Ave, LA"),
        "Out-of-stock order (blocked at Inventory)",
    )

    # Scenario 3: High fraud score — blocked at second handler
    process_order(
        Order("ORD-003", "user-789", [{"sku": "SKU-001", "quantity": 1}],
              200_000, "valid_card", "789 Risk Rd", is_guest=True,
              user_history_days=1, country_code="NG"),
        "High-risk order (blocked at FraudDetection)",
    )

    # Scenario 4: Payment declined
    process_order(
        Order("ORD-004", "user-101", [{"sku": "SKU-002", "quantity": 1}],
              3_000, "declined_card", "321 Pine St, Chicago"),
        "Payment declined (blocked at Payment)",
    )
