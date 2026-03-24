"""
Mediator Pattern — Microservice Communication Hub
==================================================
Intent: Define an object that encapsulates how a set of objects interact.
Promotes loose coupling by keeping objects from referring to each other
explicitly, and lets you vary their interaction independently.

Real-world scenario: A microservice event bus where services (Auth, Inventory,
Payment, Notification) communicate exclusively through a central mediator.
No service holds a direct reference to any other — they only know the mediator.

Pythonic notes:
- Protocol for the mediator interface enables structural subtyping
- dataclasses for immutable events
- __init_subclass__ trick to auto-register services by name
- weakref prevents memory leaks when services are deregistered
- Compared to Observer: Mediator is bidirectional and stateful; Observer is
  one-directional broadcast. Mediator *orchestrates*; Observer *notifies*.
"""
from __future__ import annotations

import weakref
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any, Callable, Protocol


# ---------------------------------------------------------------------------
# Event model
# ---------------------------------------------------------------------------

class EventType(StrEnum):
    USER_REGISTERED     = "user.registered"
    ORDER_PLACED        = "order.placed"
    PAYMENT_SUCCEEDED   = "payment.succeeded"
    PAYMENT_FAILED      = "payment.failed"
    INVENTORY_RESERVED  = "inventory.reserved"
    INVENTORY_FAILED    = "inventory.failed"
    NOTIFICATION_SENT   = "notification.sent"


@dataclass(frozen=True)
class Event:
    type: EventType
    source: str                      # service that emitted the event
    payload: dict[str, Any]
    timestamp: datetime = field(default_factory=datetime.now)

    def __str__(self) -> str:
        return f"[{self.timestamp:%H:%M:%S}] {self.source} -> {self.type}"


# ---------------------------------------------------------------------------
# Mediator protocol
# ---------------------------------------------------------------------------

class Mediator(Protocol):
    def register(self, service: "Service") -> None: ...
    def send(self, event: Event) -> None: ...
    def request(self, event: Event) -> Any: ...


# ---------------------------------------------------------------------------
# Base service
# ---------------------------------------------------------------------------

class Service:
    """Base class for all microservices. Holds a weak reference to the mediator."""

    def __init__(self, name: str) -> None:
        self.name = name
        self._mediator: weakref.ref[EventBus] | None = None

    def set_mediator(self, mediator: EventBus) -> None:
        self._mediator = weakref.ref(mediator)

    @property
    def mediator(self) -> EventBus:
        if self._mediator is None:
            raise RuntimeError(f"{self.name} has no mediator")
        bus = self._mediator()
        if bus is None:
            raise RuntimeError(f"{self.name}: mediator was garbage-collected")
        return bus

    def emit(self, event_type: EventType, payload: dict[str, Any]) -> None:
        """Convenience: emit an event through the mediator."""
        self.mediator.send(Event(type=event_type, source=self.name, payload=payload))

    def handle(self, event: Event) -> Any:
        """Override in subclasses to handle incoming events."""
        return None

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.name!r})"


# ---------------------------------------------------------------------------
# Mediator implementation — the central EventBus
# ---------------------------------------------------------------------------

class EventBus:
    """Central mediator: routes events to subscribed services.

    Services subscribe to specific event types. When an event is sent,
    the bus delivers it to all subscribers except the sender.
    """

    def __init__(self) -> None:
        self._services: dict[str, Service] = {}
        self._subscriptions: dict[EventType, list[str]] = {e: [] for e in EventType}
        self._event_log: list[Event] = []

    def register(self, service: Service) -> None:
        self._services[service.name] = service
        service.set_mediator(self)

    def subscribe(self, service: Service | str, *event_types: EventType) -> None:
        name = service if isinstance(service, str) else service.name
        for et in event_types:
            if name not in self._subscriptions[et]:
                self._subscriptions[et].append(name)

    def send(self, event: Event) -> None:
        """Fire-and-forget: deliver event to all subscribers."""
        self._event_log.append(event)
        print(f"  BUS  {event}")
        for name in self._subscriptions.get(event.type, []):
            if name != event.source:
                service = self._services.get(name)
                if service:
                    service.handle(event)

    def request(self, event: Event) -> Any:
        """Request-response: return the first non-None response."""
        self._event_log.append(event)
        for name in self._subscriptions.get(event.type, []):
            if name != event.source:
                service = self._services.get(name)
                if service:
                    result = service.handle(event)
                    if result is not None:
                        return result
        return None

    @property
    def event_log(self) -> list[Event]:
        return list(self._event_log)


# ---------------------------------------------------------------------------
# Concrete services (colleagues)
# ---------------------------------------------------------------------------

class AuthService(Service):
    """Handles user registration; notifies others of new users."""

    def __init__(self) -> None:
        super().__init__("auth")
        self._users: dict[str, dict] = {}

    def register_user(self, user_id: str, email: str, plan: str = "free") -> None:
        self._users[user_id] = {"email": email, "plan": plan}
        print(f"  AUTH  Registered user {user_id} ({email}, plan={plan})")
        self.emit(EventType.USER_REGISTERED, {
            "user_id": user_id, "email": email, "plan": plan,
        })

    def handle(self, event: Event) -> Any:
        return None


class InventoryService(Service):
    """Manages stock; reserves items when an order is placed."""

    def __init__(self) -> None:
        super().__init__("inventory")
        self._stock: dict[str, int] = {
            "SKU-001": 50, "SKU-002": 5, "SKU-003": 0,
        }

    def handle(self, event: Event) -> Any:
        match event.type:
            case EventType.ORDER_PLACED:
                return self._handle_order(event)
        return None

    def _handle_order(self, event: Event) -> None:
        order_id = event.payload["order_id"]
        items = event.payload["items"]
        for item in items:
            sku, qty = item["sku"], item["qty"]
            available = self._stock.get(sku, 0)
            if available < qty:
                print(f"  INV   Cannot reserve {qty}x {sku} (only {available} in stock)")
                self.emit(EventType.INVENTORY_FAILED, {
                    "order_id": order_id, "sku": sku,
                    "reason": f"insufficient stock ({available} < {qty})",
                })
                return
        # Reserve all items
        for item in items:
            self._stock[item["sku"]] -= item["qty"]
        print(f"  INV   Reserved items for order {order_id}: {items}")
        self.emit(EventType.INVENTORY_RESERVED, {"order_id": order_id, "items": items})


class PaymentService(Service):
    """Processes payments when inventory is confirmed reserved."""

    def __init__(self) -> None:
        super().__init__("payment")

    def handle(self, event: Event) -> Any:
        match event.type:
            case EventType.INVENTORY_RESERVED:
                self._charge(event.payload["order_id"])
        return None

    def _charge(self, order_id: str) -> None:
        # Simulate payment — order_id ending in "0" fails
        if order_id.endswith("0"):
            print(f"  PAY   Payment FAILED for {order_id}")
            self.emit(EventType.PAYMENT_FAILED, {"order_id": order_id, "reason": "card declined"})
        else:
            charge_id = f"ch_{hash(order_id) % 10**8:08d}"
            print(f"  PAY   Payment succeeded for {order_id} -> {charge_id}")
            self.emit(EventType.PAYMENT_SUCCEEDED, {"order_id": order_id, "charge_id": charge_id})


class NotificationService(Service):
    """Sends emails/SMS in response to various domain events."""

    def __init__(self) -> None:
        super().__init__("notifications")
        self._sent: list[str] = []

    def handle(self, event: Event) -> Any:
        match event.type:
            case EventType.USER_REGISTERED:
                self._send("email", event.payload["email"], "Welcome to the platform!")
            case EventType.PAYMENT_SUCCEEDED:
                self._send("email", "customer@example.com",
                           f"Your order {event.payload['order_id']} is confirmed.")
            case EventType.PAYMENT_FAILED:
                self._send("email", "customer@example.com",
                           f"Payment failed for order {event.payload['order_id']}.")
            case EventType.INVENTORY_FAILED:
                self._send("email", "customer@example.com",
                           f"Item out of stock for order {event.payload['order_id']}.")
        return None

    def _send(self, channel: str, recipient: str, body: str) -> None:
        entry = f"{channel}:{recipient}: {body}"
        self._sent.append(entry)
        print(f"  NOTIF {entry}")

    @property
    def sent(self) -> list[str]:
        return list(self._sent)


class OrderService(Service):
    """Orchestrates order placement by emitting events through the bus."""

    def __init__(self) -> None:
        super().__init__("orders")

    def place_order(self, order_id: str, user_id: str, items: list[dict]) -> None:
        print(f"\n  ORD   Placing order {order_id} for user {user_id}")
        self.emit(EventType.ORDER_PLACED, {
            "order_id": order_id,
            "user_id": user_id,
            "items": items,
        })

    def handle(self, event: Event) -> Any:
        return None


# ---------------------------------------------------------------------------
# Demo
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("=== Mediator Pattern: Microservice Event Bus ===\n")

    # Wire up the bus
    bus = EventBus()
    auth = AuthService()
    inventory = InventoryService()
    payment = PaymentService()
    notifications = NotificationService()
    orders = OrderService()

    for svc in [auth, inventory, payment, notifications, orders]:
        bus.register(svc)

    # Subscribe services to relevant events
    bus.subscribe(inventory,     EventType.ORDER_PLACED)
    bus.subscribe(payment,       EventType.INVENTORY_RESERVED)
    bus.subscribe(notifications, EventType.USER_REGISTERED,
                                 EventType.PAYMENT_SUCCEEDED,
                                 EventType.PAYMENT_FAILED,
                                 EventType.INVENTORY_FAILED)

    # --- Scenario 1: User registration ---
    print("=== Scenario 1: User Registration ===")
    auth.register_user("usr-001", "alice@example.com", plan="pro")

    # --- Scenario 2: Successful order ---
    print("\n=== Scenario 2: Successful Order ===")
    orders.place_order("ORD-1001", "usr-001", [
        {"sku": "SKU-001", "qty": 2},
        {"sku": "SKU-002", "qty": 1},
    ])

    # --- Scenario 3: Out-of-stock ---
    print("\n=== Scenario 3: Out-of-Stock Order ===")
    orders.place_order("ORD-1002", "usr-001", [{"sku": "SKU-003", "qty": 1}])

    # --- Scenario 4: Payment failure (order_id ends in 0) ---
    print("\n=== Scenario 4: Payment Failure ===")
    orders.place_order("ORD-1000", "usr-001", [{"sku": "SKU-001", "qty": 1}])

    # Summary
    print(f"\n--- Event log ({len(bus.event_log)} events) ---")
    for evt in bus.event_log:
        print(f"  {evt}")

    print(f"\n--- Notifications sent ({len(notifications.sent)}) ---")
    for n in notifications.sent:
        print(f"  {n}")
