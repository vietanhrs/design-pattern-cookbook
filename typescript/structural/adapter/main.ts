/**
 * Adapter Pattern — Payment Gateway Integration
 *
 * Problem: An e-commerce platform must support multiple payment processors
 * (Stripe, PayPal, Braintree), each with a completely different API.
 * Application code shouldn't need to know which processor it's talking to.
 *
 * Solution: Wrap each third-party API behind a common `PaymentGateway`
 * interface. The adapter translates calls from the interface into the
 * processor-specific API.
 */

// ── Target interface (what our app uses) ──────────────────────────────────────

interface PaymentGateway {
  charge(amountCents: number, currency: string, source: string, description: string): Promise<PaymentResult>;
  refund(transactionId: string, amountCents?: number): Promise<RefundResult>;
  getTransaction(transactionId: string): Promise<TransactionDetails>;
}

interface PaymentResult {
  success: boolean;
  transactionId: string;
  amountCents: number;
  currency: string;
  processorResponse: string;
}

interface RefundResult {
  success: boolean;
  refundId: string;
  amountCents: number;
}

interface TransactionDetails {
  id: string;
  status: "succeeded" | "pending" | "failed" | "refunded";
  amountCents: number;
  currency: string;
  createdAt: Date;
}

// ── Adaptee 1: Stripe SDK (incompatible interface) ────────────────────────────

// Simulates the real Stripe Node.js SDK interface
class StripeClient {
  constructor(private readonly apiKey: string) {
    console.log(`[Stripe SDK] Initialized with key ${apiKey.slice(0, 8)}...`);
  }

  async createCharge(params: {
    amount: number;       // already in cents
    currency: string;
    source: string;
    description: string;
  }): Promise<{ id: string; status: string; amount: number; currency: string }> {
    console.log(`[Stripe] Creating charge: ${params.amount} ${params.currency}`);
    return {
      id: `ch_${Math.random().toString(36).slice(2, 11)}`,
      status: "succeeded",
      amount: params.amount,
      currency: params.currency,
    };
  }

  async createRefund(params: {
    charge: string;
    amount?: number;
  }): Promise<{ id: string; amount: number; status: string }> {
    console.log(`[Stripe] Creating refund for charge ${params.charge}`);
    return {
      id: `re_${Math.random().toString(36).slice(2, 11)}`,
      amount: params.amount ?? 0,
      status: "succeeded",
    };
  }

  async retrieveCharge(chargeId: string): Promise<{
    id: string; status: string; amount: number; currency: string; created: number;
  }> {
    return {
      id: chargeId,
      status: "succeeded",
      amount: 1000,
      currency: "usd",
      created: Math.floor(Date.now() / 1000),
    };
  }
}

// ── Adaptee 2: PayPal SDK (different incompatible interface) ──────────────────

class PayPalClient {
  constructor(private readonly clientId: string, private readonly secret: string) {
    console.log(`[PayPal SDK] Initialized client ${clientId.slice(0, 8)}...`);
  }

  // PayPal uses dollars, not cents; uses "orderId" not "chargeId"
  async capturePayment(params: {
    amount: { value: string; currency_code: string };
    paymentMethod: string;
    note: string;
  }): Promise<{ id: string; status: string; purchase_units: Array<{ amount: { value: string } }> }> {
    console.log(`[PayPal] Capturing payment: $${params.amount.value} ${params.amount.currency_code}`);
    return {
      id: `PAYID-${Math.random().toString(36).slice(2, 11).toUpperCase()}`,
      status: "COMPLETED",
      purchase_units: [{ amount: { value: params.amount.value } }],
    };
  }

  async refundCapture(captureId: string, amount?: { value: string; currency_code: string }): Promise<{
    id: string; status: string; amount: { value: string; currency_code: string };
  }> {
    console.log(`[PayPal] Refunding capture ${captureId}`);
    return {
      id: `REFUND-${Math.random().toString(36).slice(2, 11).toUpperCase()}`,
      status: "COMPLETED",
      amount: amount ?? { value: "0.00", currency_code: "USD" },
    };
  }

  async showOrderDetails(orderId: string): Promise<{
    id: string; status: string; create_time: string;
    purchase_units: Array<{ amount: { value: string; currency_code: string } }>;
  }> {
    return {
      id: orderId,
      status: "COMPLETED",
      create_time: new Date().toISOString(),
      purchase_units: [{ amount: { value: "10.00", currency_code: "USD" } }],
    };
  }
}

// ── Adapters ──────────────────────────────────────────────────────────────────

class StripeAdapter implements PaymentGateway {
  constructor(private readonly stripe: StripeClient) {}

  async charge(amountCents: number, currency: string, source: string, description: string): Promise<PaymentResult> {
    // Stripe already works in cents — minimal translation needed
    const result = await this.stripe.createCharge({ amount: amountCents, currency, source, description });
    return {
      success: result.status === "succeeded",
      transactionId: result.id,
      amountCents: result.amount,
      currency: result.currency,
      processorResponse: result.status,
    };
  }

  async refund(transactionId: string, amountCents?: number): Promise<RefundResult> {
    const result = await this.stripe.createRefund({
      charge: transactionId,
      amount: amountCents,
    });
    return {
      success: result.status === "succeeded",
      refundId: result.id,
      amountCents: result.amount,
    };
  }

  async getTransaction(transactionId: string): Promise<TransactionDetails> {
    const charge = await this.stripe.retrieveCharge(transactionId);
    const statusMap: Record<string, TransactionDetails["status"]> = {
      succeeded: "succeeded",
      pending: "pending",
      failed: "failed",
    };
    return {
      id: charge.id,
      status: statusMap[charge.status] ?? "failed",
      amountCents: charge.amount,
      currency: charge.currency,
      createdAt: new Date(charge.created * 1000),  // Unix → Date
    };
  }
}

class PayPalAdapter implements PaymentGateway {
  constructor(private readonly paypal: PayPalClient) {}

  async charge(amountCents: number, currency: string, source: string, description: string): Promise<PaymentResult> {
    // Translate: cents → dollars, map field names
    const dollars = (amountCents / 100).toFixed(2);
    const result = await this.paypal.capturePayment({
      amount: { value: dollars, currency_code: currency.toUpperCase() },
      paymentMethod: source,
      note: description,
    });
    const capturedDollars = parseFloat(result.purchase_units[0].amount.value);
    return {
      success: result.status === "COMPLETED",
      transactionId: result.id,
      amountCents: Math.round(capturedDollars * 100),
      currency: currency.toUpperCase(),
      processorResponse: result.status,
    };
  }

  async refund(transactionId: string, amountCents?: number): Promise<RefundResult> {
    const amountParam = amountCents
      ? { value: (amountCents / 100).toFixed(2), currency_code: "USD" }
      : undefined;
    const result = await this.paypal.refundCapture(transactionId, amountParam);
    return {
      success: result.status === "COMPLETED",
      refundId: result.id,
      amountCents: Math.round(parseFloat(result.amount.value) * 100),
    };
  }

  async getTransaction(transactionId: string): Promise<TransactionDetails> {
    const order = await this.paypal.showOrderDetails(transactionId);
    const unit = order.purchase_units[0];
    const statusMap: Record<string, TransactionDetails["status"]> = {
      COMPLETED: "succeeded",
      CREATED: "pending",
      VOIDED: "failed",
    };
    return {
      id: order.id,
      status: statusMap[order.status] ?? "failed",
      amountCents: Math.round(parseFloat(unit.amount.value) * 100),
      currency: unit.amount.currency_code,
      createdAt: new Date(order.create_time),
    };
  }
}

// ── Application code — only knows about PaymentGateway ───────────────────────

class CheckoutService {
  constructor(private readonly gateway: PaymentGateway) {}

  async processOrder(
    orderId: string,
    amountCents: number,
    currency: string,
    paymentToken: string
  ): Promise<void> {
    console.log(`\n[Checkout] Processing order ${orderId} for ${amountCents / 100} ${currency}`);

    const result = await this.gateway.charge(
      amountCents,
      currency,
      paymentToken,
      `Order ${orderId}`
    );

    if (!result.success) {
      throw new Error(`Payment failed: ${result.processorResponse}`);
    }

    console.log(`[Checkout] Payment succeeded! Transaction: ${result.transactionId}`);

    const details = await this.gateway.getTransaction(result.transactionId);
    console.log(`[Checkout] Transaction status: ${details.status}, amount: ${details.amountCents / 100} ${details.currency}`);
  }
}

async function main() {
  // Swap out the gateway without changing CheckoutService
  const stripeGateway = new StripeAdapter(new StripeClient("sk_test_abc123def456"));
  const paypalGateway = new PayPalAdapter(new PayPalClient("client_id_xyz", "secret_abc"));

  const checkoutWithStripe = new CheckoutService(stripeGateway);
  await checkoutWithStripe.processOrder("ORD-001", 4999, "usd", "tok_visa");

  const checkoutWithPayPal = new CheckoutService(paypalGateway);
  await checkoutWithPayPal.processOrder("ORD-002", 12500, "usd", "paypal_token_xyz");

  // Refund via adapter — same interface regardless of processor
  console.log("\n[Refund] Processing partial refund via Stripe...");
  const refund = await stripeGateway.refund("ch_abc123", 1000);
  console.log(`[Refund] Success: ${refund.success}, refundId: ${refund.refundId}`);
}

main().catch(console.error);
