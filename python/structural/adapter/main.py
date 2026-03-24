"""
Adapter Pattern — Payment Gateway Integration
=============================================
Intent: Convert the interface of a class into another interface clients expect.
Lets incompatible interfaces work together.

Real-world scenario: Your application expects a unified PaymentGateway interface,
but you must integrate three legacy/third-party payment SDKs (Stripe, PayPal,
legacy in-house system) that each have completely different APIs.

Pythonic notes:
- Object adapter (composition) vs class adapter (multiple inheritance)
- Both are shown; composition is preferred (avoids MRO complexity)
- __getattr__ can proxy unknown calls — shown in the transparent adapter
- Python's duck typing means adapters are often simpler than in Java/C++
"""
from __future__ import annotations

import abc
import uuid
from dataclasses import dataclass
from typing import Any


# ---------------------------------------------------------------------------
# Target interface — what our application expects
# ---------------------------------------------------------------------------

@dataclass
class PaymentResult:
    success: bool
    transaction_id: str
    amount_cents: int
    currency: str
    gateway: str
    error_message: str = ""


class PaymentGateway(abc.ABC):
    """Target interface — the contract our application code relies on."""

    @abc.abstractmethod
    def charge(self, amount_cents: int, currency: str, token: str) -> PaymentResult: ...

    @abc.abstractmethod
    def refund(self, transaction_id: str, amount_cents: int) -> PaymentResult: ...

    @abc.abstractmethod
    def get_balance(self) -> int:
        """Return available balance in cents."""
        ...


# ---------------------------------------------------------------------------
# Adaptee 1: Stripe-like SDK (uses different naming/return types)
# ---------------------------------------------------------------------------

class StripeSDK:
    """Simulates the real Stripe Python library interface."""

    def create_payment_intent(
        self,
        amount: int,        # already in cents
        currency: str,
        payment_method: str,
    ) -> dict[str, Any]:
        txn_id = f"pi_{uuid.uuid4().hex[:16]}"
        print(f"  [Stripe SDK] PaymentIntent created: {txn_id}, ${amount/100:.2f} {currency}")
        return {"id": txn_id, "status": "succeeded", "amount": amount, "currency": currency}

    def create_refund(self, payment_intent_id: str, amount: int | None = None) -> dict[str, Any]:
        ref_id = f"re_{uuid.uuid4().hex[:12]}"
        print(f"  [Stripe SDK] Refund {ref_id} for {payment_intent_id}")
        return {"id": ref_id, "status": "succeeded", "amount": amount}

    def retrieve_balance(self) -> dict[str, Any]:
        return {"available": [{"amount": 500000, "currency": "usd"}]}


# ---------------------------------------------------------------------------
# Adaptee 2: PayPal-like SDK (completely different method names/format)
# ---------------------------------------------------------------------------

class PayPalSDK:
    """Simulates the PayPal REST API client."""

    def execute_payment(
        self,
        value: str,       # string like "49.99"
        curr: str,
        payer_id: str,
    ) -> dict[str, Any]:
        order_id = f"PAYPAL-{uuid.uuid4().hex[:10].upper()}"
        print(f"  [PayPal SDK] Payment {order_id}: {curr} {value}")
        return {"order_id": order_id, "state": "approved", "value": value, "currency": curr}

    def refund_capture(self, capture_id: str, value: str, curr: str) -> dict[str, Any]:
        ref_id = f"REF-{uuid.uuid4().hex[:8].upper()}"
        print(f"  [PayPal SDK] Refund {ref_id} for capture {capture_id}")
        return {"refund_id": ref_id, "status": "COMPLETED"}

    def get_merchant_balance(self, currency: str = "USD") -> dict[str, Any]:
        return {"available_balance": {"value": "12500.00", "currency": currency}}


# ---------------------------------------------------------------------------
# Adaptee 3: Legacy in-house payment system
# ---------------------------------------------------------------------------

class LegacyPaymentSystem:
    """A hypothetical legacy payment system with an archaic interface."""

    def process_transaction(self, cents: int, currency_code: str, card_token: str) -> tuple[bool, str]:
        """Returns (success, legacy_txn_id)."""
        legacy_id = f"TXN{uuid.uuid4().int % 10**9:09d}"
        print(f"  [Legacy] Processed: {legacy_id}, {cents} {currency_code}")
        return True, legacy_id

    def void_transaction(self, txn_id: str, cents: int) -> int:
        """Returns status code (0=success, non-zero=error)."""
        print(f"  [Legacy] Voiding {txn_id} for {cents} cents")
        return 0  # success

    def query_balance(self) -> str:
        """Returns balance as a formatted string."""
        return "$25,000.00"


# ---------------------------------------------------------------------------
# Object Adapters (composition — preferred)
# ---------------------------------------------------------------------------

class StripeAdapter(PaymentGateway):
    """Adapts StripeSDK to PaymentGateway using composition."""

    def __init__(self, stripe: StripeSDK | None = None) -> None:
        self._stripe = stripe or StripeSDK()

    def charge(self, amount_cents: int, currency: str, token: str) -> PaymentResult:
        try:
            result = self._stripe.create_payment_intent(amount_cents, currency, token)
            return PaymentResult(
                success=result["status"] == "succeeded",
                transaction_id=result["id"],
                amount_cents=result["amount"],
                currency=result["currency"].upper(),
                gateway="stripe",
            )
        except Exception as e:
            return PaymentResult(False, "", amount_cents, currency, "stripe", str(e))

    def refund(self, transaction_id: str, amount_cents: int) -> PaymentResult:
        result = self._stripe.create_refund(transaction_id, amount_cents)
        return PaymentResult(
            success=result["status"] == "succeeded",
            transaction_id=result["id"],
            amount_cents=amount_cents,
            currency="USD",
            gateway="stripe",
        )

    def get_balance(self) -> int:
        balance = self._stripe.retrieve_balance()
        return balance["available"][0]["amount"]


class PayPalAdapter(PaymentGateway):
    """Adapts PayPalSDK to PaymentGateway using composition.

    Key adaptation: convert cents (int) ↔ decimal string,
    and map PayPal's status vocabulary to our boolean success field.
    """

    def __init__(self, paypal: PayPalSDK | None = None) -> None:
        self._paypal = paypal or PayPalSDK()

    def charge(self, amount_cents: int, currency: str, token: str) -> PaymentResult:
        value = f"{amount_cents / 100:.2f}"  # cents → decimal string
        result = self._paypal.execute_payment(value, currency, token)
        return PaymentResult(
            success=result["state"] == "approved",
            transaction_id=result["order_id"],
            amount_cents=int(float(result["value"]) * 100),
            currency=result["currency"],
            gateway="paypal",
        )

    def refund(self, transaction_id: str, amount_cents: int) -> PaymentResult:
        value = f"{amount_cents / 100:.2f}"
        result = self._paypal.refund_capture(transaction_id, value, "USD")
        return PaymentResult(
            success=result["status"] == "COMPLETED",
            transaction_id=result["refund_id"],
            amount_cents=amount_cents,
            currency="USD",
            gateway="paypal",
        )

    def get_balance(self) -> int:
        balance = self._paypal.get_merchant_balance()
        return int(float(balance["available_balance"]["value"]) * 100)


class LegacyPaymentAdapter(PaymentGateway):
    """Adapts the legacy system. Also strips the dollar-sign from balance strings."""

    def __init__(self, legacy: LegacyPaymentSystem | None = None) -> None:
        self._legacy = legacy or LegacyPaymentSystem()

    def charge(self, amount_cents: int, currency: str, token: str) -> PaymentResult:
        success, txn_id = self._legacy.process_transaction(amount_cents, currency, token)
        return PaymentResult(success, txn_id, amount_cents, currency, "legacy")

    def refund(self, transaction_id: str, amount_cents: int) -> PaymentResult:
        code = self._legacy.void_transaction(transaction_id, amount_cents)
        return PaymentResult(
            success=code == 0,
            transaction_id=f"VOID-{transaction_id}",
            amount_cents=amount_cents,
            currency="USD",
            gateway="legacy",
        )

    def get_balance(self) -> int:
        raw = self._legacy.query_balance()
        # Adapt string "$25,000.00" → int cents
        return int(float(raw.replace("$", "").replace(",", "")) * 100)


# ---------------------------------------------------------------------------
# Client code — works with any gateway through the unified interface
# ---------------------------------------------------------------------------

class CheckoutService:
    """Processes payments without knowing which gateway is used."""

    def __init__(self, gateway: PaymentGateway) -> None:
        self._gateway = gateway

    def purchase(self, amount_cents: int, currency: str, payment_token: str) -> None:
        print(f"\nProcessing ${amount_cents/100:.2f} {currency}...")
        result = self._gateway.charge(amount_cents, currency, payment_token)
        if result.success:
            print(f"  Payment SUCCESS via {result.gateway}: txn={result.transaction_id}")
            # Simulate partial refund
            refund = self._gateway.refund(result.transaction_id, amount_cents // 2)
            print(f"  Partial refund {'OK' if refund.success else 'FAILED'}: txn={refund.transaction_id}")
        else:
            print(f"  Payment FAILED: {result.error_message}")

        balance = self._gateway.get_balance()
        print(f"  Gateway balance: ${balance/100:,.2f}")


if __name__ == "__main__":
    print("=== Adapter Pattern: Payment Gateway Integration ===\n")

    gateways: list[PaymentGateway] = [
        StripeAdapter(),
        PayPalAdapter(),
        LegacyPaymentAdapter(),
    ]

    service = CheckoutService(gateways[0])  # created with Stripe

    for gateway in gateways:
        service._gateway = gateway  # swap gateway at runtime
        service.purchase(4999, "USD", f"tok_{uuid.uuid4().hex[:16]}")
