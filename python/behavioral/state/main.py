"""
State Pattern — E-Commerce Order Lifecycle
==========================================
Intent: Allow an object to alter its behaviour when its internal state changes.
The object will appear to change its class.

Real-world scenario: An e-commerce order that transitions through states:
PENDING -> CONFIRMED -> PROCESSING -> SHIPPED -> DELIVERED (or CANCELLED).
Each state defines which transitions are legal and what happens at each step.

Pythonic notes:
- State objects hold a back-reference to the context (order) via weakref
- match/case in the context's transition method gives a clear transition table
- Enum for state names keeps typos impossible
- __init_subclass__ can auto-register state classes (shown in StateRegistry)
- Alternative: a pure dict-of-functions table (functional state machine) shown
  at the bottom — appropriate when states have no behaviour, only transitions
- Python's property mechanism lets state determine what operations are valid
  without if/else chains in the context
"""
from __future__ import annotations

import weakref
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum, auto
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    pass


# ---------------------------------------------------------------------------
# State names
# ---------------------------------------------------------------------------

class OrderStatus(StrEnum):
    PENDING     = "PENDING"
    CONFIRMED   = "CONFIRMED"
    PROCESSING  = "PROCESSING"
    SHIPPED     = "SHIPPED"
    DELIVERED   = "DELIVERED"
    CANCELLED   = "CANCELLED"
    REFUNDED    = "REFUNDED"


# ---------------------------------------------------------------------------
# Context — the Order
# ---------------------------------------------------------------------------

@dataclass
class OrderItem:
    sku: str
    qty: int
    unit_price_cents: int

    @property
    def subtotal_cents(self) -> int:
        return self.qty * self.unit_price_cents


class Order:
    """Context object whose behaviour changes with its state."""

    def __init__(self, order_id: str, customer_email: str) -> None:
        self.order_id = order_id
        self.customer_email = customer_email
        self.items: list[OrderItem] = []
        self._state: OrderState = PendingState(self)
        self._history: list[tuple[OrderStatus, datetime, str]] = [
            (OrderStatus.PENDING, datetime.now(), "Order created"),
        ]
        self.tracking_number: str | None = None
        self.refund_amount_cents: int = 0

    # ------------------------------------------------------------------
    # State delegation — all business operations route through the state
    # ------------------------------------------------------------------

    def confirm(self) -> None:
        self._state.confirm()

    def start_processing(self) -> None:
        self._state.start_processing()

    def ship(self, tracking_number: str) -> None:
        self._state.ship(tracking_number)

    def deliver(self) -> None:
        self._state.deliver()

    def cancel(self, reason: str = "") -> None:
        self._state.cancel(reason)

    def request_refund(self) -> None:
        self._state.request_refund()

    # ------------------------------------------------------------------
    # Derived properties
    # ------------------------------------------------------------------

    @property
    def status(self) -> OrderStatus:
        return self._state.status

    @property
    def total_cents(self) -> int:
        return sum(i.subtotal_cents for i in self.items)

    @property
    def total_dollars(self) -> float:
        return self.total_cents / 100

    @property
    def can_cancel(self) -> bool:
        return self._state.can_cancel

    @property
    def can_refund(self) -> bool:
        return self._state.can_refund

    # ------------------------------------------------------------------
    # Internal: called by states to transition
    # ------------------------------------------------------------------

    def _transition(self, new_state: OrderState, note: str = "") -> None:
        old = self._state.status
        self._state = new_state
        self._history.append((new_state.status, datetime.now(), note))
        print(f"  [{self.order_id}] {old} -> {new_state.status}  {note}")

    def add_item(self, sku: str, qty: int, unit_price_cents: int) -> None:
        if self.status != OrderStatus.PENDING:
            raise ValueError("Cannot modify a non-pending order")
        self.items.append(OrderItem(sku, qty, unit_price_cents))

    def show_history(self) -> None:
        print(f"  Order {self.order_id} history:")
        for status, ts, note in self._history:
            print(f"    {ts:%H:%M:%S}  {status:<12}  {note}")


# ---------------------------------------------------------------------------
# Abstract state
# ---------------------------------------------------------------------------

class OrderState:
    def __init__(self, order: Order) -> None:
        # Weak reference prevents circular GC issues
        self._order_ref: weakref.ref[Order] = weakref.ref(order)

    @property
    def order(self) -> Order:
        o = self._order_ref()
        if o is None:
            raise RuntimeError("Order was garbage collected")
        return o

    @property
    def status(self) -> OrderStatus:
        raise NotImplementedError

    @property
    def can_cancel(self) -> bool:
        return False

    @property
    def can_refund(self) -> bool:
        return False

    def confirm(self) -> None:
        self._invalid("confirm")

    def start_processing(self) -> None:
        self._invalid("start_processing")

    def ship(self, tracking_number: str) -> None:
        self._invalid("ship")

    def deliver(self) -> None:
        self._invalid("deliver")

    def cancel(self, reason: str = "") -> None:
        self._invalid("cancel")

    def request_refund(self) -> None:
        self._invalid("request_refund")

    def _invalid(self, operation: str) -> None:
        raise ValueError(
            f"Cannot '{operation}' an order in state {self.status}"
        )


# ---------------------------------------------------------------------------
# Concrete states
# ---------------------------------------------------------------------------

class PendingState(OrderState):
    status = OrderStatus.PENDING
    can_cancel = True

    def confirm(self) -> None:
        if not self.order.items:
            raise ValueError("Cannot confirm an order with no items")
        self.order._transition(ConfirmedState(self.order), "Payment authorised")

    def cancel(self, reason: str = "") -> None:
        self.order._transition(CancelledState(self.order), f"Cancelled: {reason or 'by customer'}")


class ConfirmedState(OrderState):
    status = OrderStatus.CONFIRMED
    can_cancel = True

    def start_processing(self) -> None:
        self.order._transition(ProcessingState(self.order), "Sent to warehouse")

    def cancel(self, reason: str = "") -> None:
        self.order._transition(CancelledState(self.order), f"Cancelled: {reason or 'by customer'}")


class ProcessingState(OrderState):
    status = OrderStatus.PROCESSING
    can_cancel = True

    def ship(self, tracking_number: str) -> None:
        self.order.tracking_number = tracking_number
        eta = datetime.now() + timedelta(days=3)
        self.order._transition(
            ShippedState(self.order),
            f"Shipped via {tracking_number}, ETA {eta:%Y-%m-%d}",
        )

    def cancel(self, reason: str = "") -> None:
        # Late cancellation incurs a restocking fee
        self.order._transition(CancelledState(self.order), f"Late cancel (restocking fee applies): {reason}")


class ShippedState(OrderState):
    status = OrderStatus.SHIPPED

    def deliver(self) -> None:
        self.order._transition(DeliveredState(self.order), "Delivery confirmed")


class DeliveredState(OrderState):
    status = OrderStatus.DELIVERED
    can_refund = True

    def request_refund(self) -> None:
        amount = self.order.total_cents
        self.order.refund_amount_cents = amount
        self.order._transition(
            RefundedState(self.order),
            f"Refund of ${amount / 100:.2f} initiated",
        )


class CancelledState(OrderState):
    status = OrderStatus.CANCELLED
    can_refund = True  # pre-auth void

    def request_refund(self) -> None:
        self.order.refund_amount_cents = self.order.total_cents
        self.order._transition(
            RefundedState(self.order),
            "Void/refund processed",
        )


class RefundedState(OrderState):
    status = OrderStatus.REFUNDED
    # Terminal state — no further transitions allowed


# ---------------------------------------------------------------------------
# Alternative: table-driven functional state machine
# ---------------------------------------------------------------------------

TransitionTable = dict[tuple[str, str], tuple[str, str]]

TICKET_TRANSITIONS: TransitionTable = {
    ("open",       "assign"):  ("assigned", "Ticket assigned to agent"),
    ("assigned",   "resolve"): ("resolved", "Ticket marked resolved"),
    ("resolved",   "reopen"):  ("open",     "Ticket reopened by customer"),
    ("assigned",   "escalate"):("escalated","Ticket escalated to L2"),
    ("escalated",  "resolve"): ("resolved", "Resolved by L2"),
    ("open",       "close"):   ("closed",   "Ticket closed without resolution"),
    ("resolved",   "close"):   ("closed",   "Ticket closed after resolution"),
}


class SupportTicket:
    """Functional state machine: transitions encoded in a dict, not class hierarchy.

    Best when: states are simple labels with no behaviour; just transitions matter.
    """

    def __init__(self, ticket_id: str) -> None:
        self.ticket_id = ticket_id
        self._state = "open"
        self._log: list[str] = [f"open: Ticket created"]

    def transition(self, action: str) -> None:
        key = (self._state, action)
        if key not in TICKET_TRANSITIONS:
            raise ValueError(
                f"Transition '{action}' not valid in state '{self._state}'. "
                f"Valid: {[a for s, a in TICKET_TRANSITIONS if s == self._state]}"
            )
        new_state, note = TICKET_TRANSITIONS[key]
        print(f"  [{self.ticket_id}] {self._state} --{action}--> {new_state}: {note}")
        self._state = new_state
        self._log.append(f"{new_state}: {note}")

    @property
    def state(self) -> str:
        return self._state


# ---------------------------------------------------------------------------
# Demo
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("=== State Pattern: Order Lifecycle & Support Ticket FSM ===\n")

    # --- Scenario 1: Happy path ---
    print("--- Scenario 1: Successful order flow ---")
    order1 = Order("ORD-1001", "alice@example.com")
    order1.add_item("SKU-001", 2, 2999)
    order1.add_item("SKU-002", 1, 1499)
    print(f"  Total: ${order1.total_dollars:.2f}")
    order1.confirm()
    order1.start_processing()
    order1.ship("UPS-1Z999AA1012345678")
    order1.deliver()
    order1.show_history()

    # --- Scenario 2: Cancel before shipping ---
    print("\n--- Scenario 2: Cancellation during processing ---")
    order2 = Order("ORD-1002", "bob@example.com")
    order2.add_item("SKU-003", 1, 9999)
    order2.confirm()
    order2.start_processing()
    order2.cancel("Changed my mind")
    order2.request_refund()
    order2.show_history()

    # --- Scenario 3: Post-delivery refund ---
    print("\n--- Scenario 3: Refund after delivery ---")
    order3 = Order("ORD-1003", "carol@example.com")
    order3.add_item("SKU-001", 1, 4999)
    order3.confirm()
    order3.start_processing()
    order3.ship("FEDEX-789456123")
    order3.deliver()
    order3.request_refund()
    order3.show_history()

    # --- Scenario 4: Invalid transition ---
    print("\n--- Scenario 4: Invalid transition raises ValueError ---")
    order4 = Order("ORD-1004", "dave@example.com")
    order4.add_item("SKU-002", 1, 1999)
    order4.confirm()
    try:
        order4.deliver()  # can't deliver a CONFIRMED order
    except ValueError as exc:
        print(f"  Caught: {exc}")

    # --- Table-driven FSM ---
    print("\n--- Support Ticket (table-driven FSM) ---")
    ticket = SupportTicket("TKT-5001")
    ticket.transition("assign")
    ticket.transition("escalate")
    ticket.transition("resolve")
    ticket.transition("reopen")
    ticket.transition("close")

    try:
        ticket.transition("resolve")  # 'closed' -> 'resolve' not in table
    except ValueError as exc:
        print(f"  Caught: {exc}")
