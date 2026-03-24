"""
Factory Method Pattern — Notification System
=============================================
Intent: Define an interface for creating an object, but let subclasses decide
which class to instantiate.

Real-world scenario: A notification service that sends alerts via different
channels (Email, SMS, Push, Slack). New channels can be added without changing
the core notification logic.

Pythonic notes:
- Abstract base classes via ABC enforce the interface contract
- Class registry pattern (dict mapping) is often more Pythonic than subclassing
- Python's __init_subclass__ can auto-register concrete factories
"""
from __future__ import annotations

import abc
import smtplib
from dataclasses import dataclass
from datetime import datetime
from typing import ClassVar


# ---------------------------------------------------------------------------
# Product hierarchy
# ---------------------------------------------------------------------------

@dataclass
class NotificationResult:
    channel: str
    recipient: str
    sent_at: datetime
    success: bool
    message_id: str | None = None
    error: str | None = None


class Notification(abc.ABC):
    """Abstract product: a sendable notification."""

    @abc.abstractmethod
    def send(self, recipient: str, subject: str, body: str) -> NotificationResult:
        """Send the notification and return a result."""
        ...

    @abc.abstractmethod
    def validate_recipient(self, recipient: str) -> bool:
        """Validate the recipient format for this channel."""
        ...


class EmailNotification(Notification):
    """Concrete product: Email via SMTP."""

    def __init__(self, smtp_host: str = "smtp.example.com", port: int = 587) -> None:
        self._smtp_host = smtp_host
        self._port = port

    def validate_recipient(self, recipient: str) -> bool:
        return "@" in recipient and "." in recipient.split("@")[-1]

    def send(self, recipient: str, subject: str, body: str) -> NotificationResult:
        if not self.validate_recipient(recipient):
            return NotificationResult(
                channel="email", recipient=recipient,
                sent_at=datetime.now(), success=False,
                error="Invalid email address",
            )
        # Simulate send (real code would use smtplib)
        print(f"  [EMAIL] To: {recipient} | Subject: {subject}")
        print(f"          Body: {body[:60]}...")
        return NotificationResult(
            channel="email", recipient=recipient,
            sent_at=datetime.now(), success=True,
            message_id=f"email-{hash(recipient + subject) % 100000:05d}",
        )


class SMSNotification(Notification):
    """Concrete product: SMS via a gateway."""

    MAX_CHARS = 160

    def __init__(self, api_key: str = "demo-key") -> None:
        self._api_key = api_key

    def validate_recipient(self, recipient: str) -> bool:
        # Simplified E.164 check
        digits = recipient.replace("+", "").replace("-", "").replace(" ", "")
        return digits.isdigit() and 7 <= len(digits) <= 15

    def send(self, recipient: str, subject: str, body: str) -> NotificationResult:
        if not self.validate_recipient(recipient):
            return NotificationResult(
                channel="sms", recipient=recipient,
                sent_at=datetime.now(), success=False,
                error="Invalid phone number",
            )
        message = f"{subject}: {body}"[: self.MAX_CHARS]
        print(f"  [SMS]   To: {recipient} | Message ({len(message)} chars): {message[:50]}...")
        return NotificationResult(
            channel="sms", recipient=recipient,
            sent_at=datetime.now(), success=True,
            message_id=f"sms-{hash(recipient) % 100000:05d}",
        )


class SlackNotification(Notification):
    """Concrete product: Slack webhook notification."""

    def __init__(self, workspace: str = "my-team") -> None:
        self._workspace = workspace

    def validate_recipient(self, recipient: str) -> bool:
        # Slack channels start with # or @ for DMs
        return recipient.startswith(("#", "@"))

    def send(self, recipient: str, subject: str, body: str) -> NotificationResult:
        if not self.validate_recipient(recipient):
            return NotificationResult(
                channel="slack", recipient=recipient,
                sent_at=datetime.now(), success=False,
                error="Slack recipient must start with # (channel) or @ (user)",
            )
        print(f"  [SLACK] To: {self._workspace}/{recipient} | {subject}: {body[:50]}...")
        return NotificationResult(
            channel="slack", recipient=recipient,
            sent_at=datetime.now(), success=True,
            message_id=f"slack-{hash(recipient + subject) % 100000:05d}",
        )


# ---------------------------------------------------------------------------
# Creator hierarchy
# ---------------------------------------------------------------------------

class NotificationFactory(abc.ABC):
    """Abstract creator — declares the factory method."""

    # Subclasses auto-register when defined (see __init_subclass__)
    _registry: ClassVar[dict[str, type[NotificationFactory]]] = {}

    def __init_subclass__(cls, channel: str = "", **kwargs: object) -> None:
        """Auto-register concrete factories by channel name."""
        super().__init_subclass__(**kwargs)
        if channel:
            NotificationFactory._registry[channel] = cls

    @abc.abstractmethod
    def create_notification(self) -> Notification:
        """Factory method — subclasses decide what to instantiate."""
        ...

    def notify(self, recipient: str, subject: str, body: str) -> NotificationResult:
        """Template method that uses the factory method."""
        notification = self.create_notification()
        print(f"\nSending via {self.__class__.__name__}:")
        return notification.send(recipient, subject, body)

    @classmethod
    def for_channel(cls, channel: str, **kwargs: object) -> NotificationFactory:
        """Registry-based creation — an alternative to subclassing."""
        if channel not in cls._registry:
            available = ", ".join(cls._registry)
            raise ValueError(f"Unknown channel '{channel}'. Available: {available}")
        return cls._registry[channel](**kwargs)  # type: ignore[call-arg]


class EmailNotificationFactory(NotificationFactory, channel="email"):
    def __init__(self, smtp_host: str = "smtp.example.com") -> None:
        self._smtp_host = smtp_host

    def create_notification(self) -> Notification:
        return EmailNotification(smtp_host=self._smtp_host)


class SMSNotificationFactory(NotificationFactory, channel="sms"):
    def __init__(self, api_key: str = "demo-key") -> None:
        self._api_key = api_key

    def create_notification(self) -> Notification:
        return SMSNotification(api_key=self._api_key)


class SlackNotificationFactory(NotificationFactory, channel="slack"):
    def __init__(self, workspace: str = "my-team") -> None:
        self._workspace = workspace

    def create_notification(self) -> Notification:
        return SlackNotification(workspace=self._workspace)


# ---------------------------------------------------------------------------
# Client code
# ---------------------------------------------------------------------------

def send_alert(factory: NotificationFactory, recipient: str, severity: str, message: str) -> None:
    """Client code works with any factory through the abstract interface."""
    result = factory.notify(
        recipient=recipient,
        subject=f"[{severity.upper()}] System Alert",
        body=message,
    )
    status = "OK" if result.success else f"FAILED: {result.error}"
    print(f"  => Result: {status} (id={result.message_id})")


if __name__ == "__main__":
    print("=== Factory Method Pattern: Notification System ===\n")

    # Direct factory instantiation
    factories: list[tuple[NotificationFactory, str]] = [
        (EmailNotificationFactory(), "ops@company.com"),
        (SMSNotificationFactory(), "+1-555-0123"),
        (SlackNotificationFactory(workspace="eng-team"), "#incidents"),
    ]

    for factory, recipient in factories:
        send_alert(factory, recipient, "critical", "Database CPU at 98% — immediate attention required.")

    # Registry-based creation (more dynamic)
    print("\n--- Registry-based creation ---")
    for channel, recipient in [("email", "cto@company.com"), ("slack", "@oncall")]:
        factory = NotificationFactory.for_channel(channel)
        send_alert(factory, recipient, "warning", "Memory usage above threshold.")

    print(f"\nRegistered channels: {list(NotificationFactory._registry.keys())}")
