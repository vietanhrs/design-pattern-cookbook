"""
Observer Pattern — Event-Driven Monitoring System
==================================================
Intent: Define a one-to-many dependency between objects so that when one object
changes state, all its dependents are notified and updated automatically.

Real-world scenario: An infrastructure monitoring system where metrics
(CPU, memory, disk) are the subjects, and various observers react to changes:
alerting, logging, auto-scaling, dashboard updates.

Pythonic notes:
- Python's built-in weakref.WeakSet prevents memory leaks from forgotten observers
- typing.Protocol for structural subtyping (no ABC needed for observers)
- Async variant shown using asyncio
- functools.partial and lambdas as lightweight "observers"
- Python stdlib already has: threading.Event, queue.Queue (observer-like)
"""
from __future__ import annotations

import abc
import weakref
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Protocol, runtime_checkable


# ---------------------------------------------------------------------------
# Event system
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class MetricEvent:
    source: str           # e.g. "web-server-01"
    metric: str           # e.g. "cpu_percent"
    value: float
    unit: str
    timestamp: datetime = field(default_factory=datetime.now)
    tags: dict[str, str] = field(default_factory=dict)

    def __str__(self) -> str:
        return f"[{self.timestamp:%H:%M:%S}] {self.source}/{self.metric}={self.value}{self.unit}"


# ---------------------------------------------------------------------------
# Observer interface (Protocol — structural subtyping)
# ---------------------------------------------------------------------------

@runtime_checkable
class MetricObserver(Protocol):
    """Any object with `on_metric(event)` is a valid observer — no inheritance needed."""
    def on_metric(self, event: MetricEvent) -> None: ...


# ---------------------------------------------------------------------------
# Subject
# ---------------------------------------------------------------------------

class MetricPublisher:
    """Subject: publishes metric events to registered observers.

    Uses weakref.WeakSet so observers that go out of scope are auto-removed,
    preventing memory leaks in long-running services.
    """

    def __init__(self, name: str) -> None:
        self.name = name
        # Per-metric observers — weak references
        self._observers: dict[str | None, weakref.WeakSet] = defaultdict(weakref.WeakSet)
        # Track last seen values for change detection
        self._last_values: dict[str, float] = {}

    def subscribe(self, observer: MetricObserver, metric: str | None = None) -> None:
        """Subscribe to a specific metric, or None to subscribe to all."""
        if not isinstance(observer, MetricObserver):
            raise TypeError(f"{observer!r} does not implement MetricObserver protocol")
        self._observers[metric].add(observer)  # type: ignore[arg-type]

    def unsubscribe(self, observer: MetricObserver, metric: str | None = None) -> None:
        self._observers[metric].discard(observer)  # type: ignore[arg-type]

    def publish(self, metric: str, value: float, unit: str = "", **tags: str) -> None:
        event = MetricEvent(
            source=self.name,
            metric=metric,
            value=value,
            unit=unit,
            tags=tags,
        )
        self._last_values[metric] = value

        # Notify metric-specific observers and catch-all (None key) observers
        notified: set[int] = set()
        for key in (metric, None):
            for observer in list(self._observers[key]):  # copy to handle concurrent modification
                if id(observer) not in notified:
                    observer.on_metric(event)
                    notified.add(id(observer))


# ---------------------------------------------------------------------------
# Concrete observers
# ---------------------------------------------------------------------------

class AlertingObserver:
    """Sends alerts when metrics cross configured thresholds."""

    def __init__(self, name: str, thresholds: dict[str, float]) -> None:
        self._name = name
        self._thresholds = thresholds
        self._alert_count = 0

    def on_metric(self, event: MetricEvent) -> None:
        threshold = self._thresholds.get(event.metric)
        if threshold is not None and event.value > threshold:
            self._alert_count += 1
            print(
                f"  🚨 [{self._name}] ALERT: {event.source}/{event.metric} = "
                f"{event.value}{event.unit} > threshold {threshold}{event.unit}"
            )


class MetricsAggregator:
    """Computes rolling statistics across received events."""

    def __init__(self) -> None:
        self._data: dict[str, list[float]] = defaultdict(list)

    def on_metric(self, event: MetricEvent) -> None:
        key = f"{event.source}/{event.metric}"
        self._data[key].append(event.value)

    def summary(self) -> dict[str, dict[str, float]]:
        result = {}
        for key, values in self._data.items():
            result[key] = {
                "count": len(values),
                "min": min(values),
                "max": max(values),
                "avg": sum(values) / len(values),
            }
        return result


class AuditLogger:
    """Logs all events to an audit trail."""

    def __init__(self) -> None:
        self._log: list[str] = []

    def on_metric(self, event: MetricEvent) -> None:
        entry = str(event)
        self._log.append(entry)
        print(f"  📝 [AUDIT] {entry}")

    @property
    def entries(self) -> list[str]:
        return list(self._log)


class AutoScaler:
    """Triggers scaling actions based on CPU metrics."""

    def __init__(self, scale_up_threshold: float = 80.0, scale_down_threshold: float = 20.0) -> None:
        self._up = scale_up_threshold
        self._down = scale_down_threshold
        self._current_instances = 3

    def on_metric(self, event: MetricEvent) -> None:
        if event.metric != "cpu_percent":
            return
        if event.value > self._up and self._current_instances < 10:
            self._current_instances += 1
            print(f"  📈 [AutoScaler] CPU={event.value:.0f}% → scaling UP to {self._current_instances} instances")
        elif event.value < self._down and self._current_instances > 1:
            self._current_instances -= 1
            print(f"  📉 [AutoScaler] CPU={event.value:.0f}% → scaling DOWN to {self._current_instances} instances")


# ---------------------------------------------------------------------------
# Lightweight functional observer (callable as observer)
# ---------------------------------------------------------------------------

class CallableObserver:
    """Wraps any callable as an observer — no class needed."""

    def __init__(self, fn: Callable[[MetricEvent], None]) -> None:
        self._fn = fn

    def on_metric(self, event: MetricEvent) -> None:
        self._fn(event)


# ---------------------------------------------------------------------------
# Event bus — decoupled pub/sub across many topics
# ---------------------------------------------------------------------------

class EventBus:
    """Decoupled publish/subscribe bus for application-wide events.

    Unlike MetricPublisher, the bus is not tied to a specific domain —
    any string topic can be used.
    """

    def __init__(self) -> None:
        self._subscribers: dict[str, list[Callable]] = defaultdict(list)

    def subscribe(self, topic: str, handler: Callable[[Any], None]) -> None:
        self._subscribers[topic].append(handler)

    def publish(self, topic: str, payload: Any) -> None:
        for handler in self._subscribers.get(topic, []):
            handler(payload)

    def unsubscribe(self, topic: str, handler: Callable[[Any], None]) -> None:
        self._subscribers[topic] = [
            h for h in self._subscribers[topic] if h is not handler
        ]


if __name__ == "__main__":
    print("=== Observer Pattern: Infrastructure Monitoring System ===\n")

    # Create publisher (subject)
    server = MetricPublisher("web-server-01")

    # Create observers
    alerter = AlertingObserver("PagerDuty", {
        "cpu_percent": 85.0,
        "memory_percent": 90.0,
        "disk_percent": 95.0,
    })
    aggregator = MetricsAggregator()
    logger = AuditLogger()
    scaler = AutoScaler(scale_up_threshold=80.0, scale_down_threshold=30.0)

    # Subscribe observers
    server.subscribe(alerter)           # all metrics
    server.subscribe(aggregator)        # all metrics
    server.subscribe(scaler, "cpu_percent")  # only CPU
    server.subscribe(logger, "disk_percent") # only disk

    # Lightweight callable observer
    dashboard = CallableObserver(
        lambda e: print(f"  📊 [Dashboard] {e.metric}={e.value}{e.unit} on {e.source}")
    )
    server.subscribe(dashboard, "cpu_percent")

    print("--- Publishing metrics ---\n")

    metric_readings = [
        ("cpu_percent", 45.0, "%"),
        ("memory_percent", 67.0, "%"),
        ("cpu_percent", 88.0, "%"),   # triggers alert + scale-up
        ("disk_percent", 96.0, "%"),  # triggers alert
        ("cpu_percent", 25.0, "%"),   # triggers scale-down
        ("memory_percent", 92.0, "%"),# triggers alert
    ]

    for metric, value, unit in metric_readings:
        print(f"\nPublishing: {metric}={value}{unit}")
        server.publish(metric, value, unit, env="production", region="us-east-1")

    print("\n--- Aggregated Statistics ---")
    stats = aggregator.summary()
    for key, s in stats.items():
        print(f"  {key}: avg={s['avg']:.1f}, min={s['min']}, max={s['max']}, n={int(s['count'])}")

    print("\n--- Event Bus Demo ---")
    bus = EventBus()

    def on_user_signup(data: dict) -> None:
        print(f"  [EmailService] Sending welcome email to {data['email']}")

    def on_user_signup_2(data: dict) -> None:
        print(f"  [Analytics] Tracking new user: {data['user_id']}")

    bus.subscribe("user.signup", on_user_signup)
    bus.subscribe("user.signup", on_user_signup_2)
    bus.subscribe("order.placed", lambda d: print(f"  [Fulfillment] New order: {d['order_id']}"))

    bus.publish("user.signup", {"user_id": "usr-123", "email": "alice@example.com"})
    bus.publish("order.placed", {"order_id": "ORD-456", "total": 4999})
