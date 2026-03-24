/**
 * Strategy Pattern — Payment Processing Gateway
 *
 * Problem: An e-commerce checkout must support credit cards, PayPal, bank
 * transfers, and cryptocurrency. Each method has different validation rules,
 * fee calculations, idempotency requirements, and refund flows. Embedding all
 * payment logic in one class via if/switch creates a monolith that's hard to
 * test in isolation, violates the open/closed principle, and forces redeployment
 * of unrelated code for every new payment method.
 *
 * Solution: Define a PaymentStrategy interface. Each payment method is an
 * independent, separately testable strategy class. The CheckoutService accepts
 * a strategy and delegates all payment operations to it. Strategies can be
 * selected, swapped, or composed at runtime without changing the service.
 */

// ── Domain types ──────────────────────────────────────────────────────────────

interface Money {
  amount: number;
  currency: string;
}

interface Customer {
  id: string;
  email: string;
  country: string;
}

interface PaymentResult {
  success: boolean;
  transactionId: string;
  fee: Money;
  netAmount: Money;
  timestamp: Date;
  providerRef?: string;
  errorCode?: string;
  errorMessage?: string;
}

interface RefundResult {
  success: boolean;
  refundId: string;
  amount: Money;
  estimatedArrival: string;
  errorMessage?: string;
}

// ── Strategy interface ────────────────────────────────────────────────────────

interface PaymentStrategy {
  readonly name: string;

  /** Validate payment credentials/details before attempting charge. */
  validate(details: Record<string, unknown>): { valid: boolean; errors: string[] };

  /** Charge the customer. */
  charge(amount: Money, customer: Customer, details: Record<string, unknown>, idempotencyKey: string): Promise<PaymentResult>;

  /** Refund a previous transaction. */
  refund(transactionId: string, amount: Money, reason: string): Promise<RefundResult>;

  /** Calculate the fee this strategy charges on a given amount. */
  calculateFee(amount: Money): Money;
}

// ── Helpers ───────────────────────────────────────────────────────────────────

function randomId(prefix: string): string {
  return `${prefix}_${Math.random().toString(36).slice(2, 10)}`;
}

function subtractFee(amount: Money, fee: Money): Money {
  return { amount: Math.round((amount.amount - fee.amount) * 100) / 100, currency: amount.currency };
}

// ── Concrete Strategies ───────────────────────────────────────────────────────

class CreditCardStrategy implements PaymentStrategy {
  readonly name = "credit_card";

  // Fee: 2.9% + $0.30 per transaction
  calculateFee(amount: Money): Money {
    return { amount: Math.round((amount.amount * 0.029 + 0.30) * 100) / 100, currency: amount.currency };
  }

  validate(details: Record<string, unknown>): { valid: boolean; errors: string[] } {
    const errors: string[] = [];
    const number = String(details.cardNumber ?? "").replace(/\s/g, "");
    const expiry = String(details.expiry ?? "");
    const cvv    = String(details.cvv ?? "");
    const name   = String(details.cardholderName ?? "");

    if (!/^\d{16}$/.test(number))   errors.push("Card number must be 16 digits");
    if (!/^\d{2}\/\d{2}$/.test(expiry)) errors.push("Expiry must be MM/YY");
    if (!/^\d{3,4}$/.test(cvv))     errors.push("CVV must be 3-4 digits");
    if (!name.trim())                errors.push("Cardholder name is required");

    // Luhn check (simplified)
    const digits = number.split("").map(Number).reverse();
    const luhnSum = digits.reduce((sum, d, i) => {
      if (i % 2 === 1) { d *= 2; if (d > 9) d -= 9; }
      return sum + d;
    }, 0);
    if (luhnSum % 10 !== 0) errors.push("Card number failed Luhn check");

    return { valid: errors.length === 0, errors };
  }

  async charge(amount: Money, customer: Customer, details: Record<string, unknown>, idempotencyKey: string): Promise<PaymentResult> {
    const fee = this.calculateFee(amount);
    console.log(`  [CreditCard] Charging ${customer.email} $${amount.amount} via card ending ${String(details.cardNumber ?? "").slice(-4)}`);
    console.log(`  [CreditCard] Fee: $${fee.amount} (2.9% + $0.30)  |  Idempotency: ${idempotencyKey}`);

    // Simulate 3D-Secure for EU customers
    if (customer.country === "DE" || customer.country === "FR") {
      console.log(`  [CreditCard] 3D-Secure verification triggered for EU customer`);
    }

    return {
      success: true,
      transactionId: randomId("txn"),
      fee,
      netAmount: subtractFee(amount, fee),
      timestamp: new Date(),
      providerRef: randomId("stripe"),
    };
  }

  async refund(transactionId: string, amount: Money, reason: string): Promise<RefundResult> {
    console.log(`  [CreditCard] Refunding $${amount.amount} for txn ${transactionId}: ${reason}`);
    return {
      success: true,
      refundId: randomId("re"),
      amount,
      estimatedArrival: "5-10 business days",
    };
  }
}

class PayPalStrategy implements PaymentStrategy {
  readonly name = "paypal";

  // Fee: 3.49% + fixed fee by currency
  calculateFee(amount: Money): Money {
    const fixed = amount.currency === "USD" ? 0.49 : 0.35;
    return { amount: Math.round((amount.amount * 0.0349 + fixed) * 100) / 100, currency: amount.currency };
  }

  validate(details: Record<string, unknown>): { valid: boolean; errors: string[] } {
    const errors: string[] = [];
    const email = String(details.paypalEmail ?? "");
    if (!/^[^@]+@[^@]+\.[^@]+$/.test(email)) errors.push("Valid PayPal email required");
    return { valid: errors.length === 0, errors };
  }

  async charge(amount: Money, customer: Customer, details: Record<string, unknown>, idempotencyKey: string): Promise<PaymentResult> {
    const fee = this.calculateFee(amount);
    console.log(`  [PayPal] Charging via ${details.paypalEmail} for ${customer.email}`);
    console.log(`  [PayPal] Fee: $${fee.amount} (3.49% + $0.49)  |  Order ID: ${idempotencyKey}`);

    // PayPal redirects for buyer protection confirmation
    console.log(`  [PayPal] Buyer protection applied — instant payment confirmation`);

    return {
      success: true,
      transactionId: randomId("txn"),
      fee,
      netAmount: subtractFee(amount, fee),
      timestamp: new Date(),
      providerRef: randomId("PP"),
    };
  }

  async refund(transactionId: string, amount: Money, reason: string): Promise<RefundResult> {
    console.log(`  [PayPal] Initiating refund for ${transactionId}: ${reason}`);
    return {
      success: true,
      refundId: randomId("PPREF"),
      amount,
      estimatedArrival: "3-5 business days",
    };
  }
}

class BankTransferStrategy implements PaymentStrategy {
  readonly name = "bank_transfer";

  // Flat fee: $1.50
  calculateFee(amount: Money): Money {
    return { amount: 1.50, currency: amount.currency };
  }

  validate(details: Record<string, unknown>): { valid: boolean; errors: string[] } {
    const errors: string[] = [];
    if (!details.routingNumber || !/^\d{9}$/.test(String(details.routingNumber)))
      errors.push("Routing number must be 9 digits");
    if (!details.accountNumber || !/^\d{4,17}$/.test(String(details.accountNumber)))
      errors.push("Account number must be 4-17 digits");
    if (!details.accountType || !["checking", "savings"].includes(String(details.accountType)))
      errors.push("Account type must be 'checking' or 'savings'");
    return { valid: errors.length === 0, errors };
  }

  async charge(amount: Money, customer: Customer, details: Record<string, unknown>, idempotencyKey: string): Promise<PaymentResult> {
    const fee = this.calculateFee(amount);
    console.log(`  [BankTransfer] ACH debit from ...${String(details.accountNumber ?? "").slice(-4)} (${details.accountType})`);
    console.log(`  [BankTransfer] Fee: $${fee.amount} flat  |  ACH trace: ${idempotencyKey}`);
    console.log(`  [BankTransfer] Note: funds will clear in 1-3 business days`);

    return {
      success: true,
      transactionId: randomId("ach"),
      fee,
      netAmount: subtractFee(amount, fee),
      timestamp: new Date(),
      providerRef: randomId("NACHA"),
    };
  }

  async refund(transactionId: string, amount: Money, reason: string): Promise<RefundResult> {
    console.log(`  [BankTransfer] ACH return for ${transactionId}: ${reason}`);
    return {
      success: true,
      refundId: randomId("ach_ret"),
      amount,
      estimatedArrival: "1-3 business days",
    };
  }
}

class CryptoStrategy implements PaymentStrategy {
  readonly name = "crypto";

  constructor(
    private readonly acceptedCoins: string[] = ["BTC", "ETH", "USDC"]
  ) {}

  // 1% network fee
  calculateFee(amount: Money): Money {
    return { amount: Math.round(amount.amount * 0.01 * 100) / 100, currency: amount.currency };
  }

  validate(details: Record<string, unknown>): { valid: boolean; errors: string[] } {
    const errors: string[] = [];
    const coin    = String(details.coin ?? "").toUpperCase();
    const address = String(details.walletAddress ?? "");

    if (!this.acceptedCoins.includes(coin))
      errors.push(`Coin must be one of: ${this.acceptedCoins.join(", ")}`);
    if (!address || address.length < 26)
      errors.push("Invalid wallet address");

    return { valid: errors.length === 0, errors };
  }

  async charge(amount: Money, customer: Customer, details: Record<string, unknown>, idempotencyKey: string): Promise<PaymentResult> {
    const fee = this.calculateFee(amount);
    const coin = String(details.coin ?? "").toUpperCase();
    console.log(`  [Crypto] Awaiting ${coin} payment of $${amount.amount} from ${customer.email}`);
    console.log(`  [Crypto] Network fee: $${fee.amount} (1%)  |  Mempool TX: ${idempotencyKey}`);
    console.log(`  [Crypto] Requires 2 confirmations (~20 minutes for BTC, ~30 seconds for ETH)`);

    return {
      success: true,
      transactionId: randomId("txn"),
      fee,
      netAmount: subtractFee(amount, fee),
      timestamp: new Date(),
      providerRef: randomId("0x"),
    };
  }

  async refund(transactionId: string, amount: Money, reason: string): Promise<RefundResult> {
    console.log(`  [Crypto] Crypto refunds require manual wallet-to-wallet transfer: ${transactionId}`);
    return {
      success: false,
      refundId: "",
      amount,
      estimatedArrival: "Manual process — contact support",
      errorMessage: "Crypto payments are non-reversible on-chain; manual refund required",
    };
  }
}

// ── Context — CheckoutService ─────────────────────────────────────────────────

interface CheckoutOptions {
  amount: Money;
  customer: Customer;
  paymentDetails: Record<string, unknown>;
  orderId: string;
}

class CheckoutService {
  private strategy: PaymentStrategy;

  constructor(strategy: PaymentStrategy) {
    this.strategy = strategy;
  }

  // Swap payment method at runtime (e.g. customer changes preference)
  setStrategy(strategy: PaymentStrategy): void {
    console.log(`  [Checkout] Payment method changed to: ${strategy.name}`);
    this.strategy = strategy;
  }

  async checkout(options: CheckoutOptions): Promise<PaymentResult | null> {
    console.log(`\n  [Checkout] Processing $${options.amount.amount} via ${this.strategy.name}`);

    // Validate first
    const { valid, errors } = this.strategy.validate(options.paymentDetails);
    if (!valid) {
      console.log(`  [Checkout] Validation failed: ${errors.join("; ")}`);
      return null;
    }

    const fee = this.strategy.calculateFee(options.amount);
    console.log(`  [Checkout] Estimated fee: $${fee.amount} | Net: $${subtractFee(options.amount, fee).amount}`);

    try {
      const result = await this.strategy.charge(
        options.amount,
        options.customer,
        options.paymentDetails,
        `idem_${options.orderId}`
      );
      console.log(`  [Checkout] Success! Transaction: ${result.transactionId}`);
      return result;
    } catch (err) {
      console.log(`  [Checkout] Charge failed: ${err}`);
      return null;
    }
  }

  async refund(transactionId: string, amount: Money, reason: string): Promise<RefundResult> {
    console.log(`\n  [Checkout] Refunding $${amount.amount} via ${this.strategy.name}`);
    return this.strategy.refund(transactionId, amount, reason);
  }
}

// ── Demo ─────────────────────────────────────────────────────────────────────

async function main() {
  console.log("=== Payment Gateway — Strategy Pattern ===\n");

  const customer: Customer = { id: "cust_001", email: "alice@example.com", country: "US" };
  const euCustomer: Customer = { id: "cust_002", email: "hans@example.de", country: "DE" };

  const checkout = new CheckoutService(new CreditCardStrategy());

  // ── 1. Credit card — happy path ───────────────────────────────────────────
  console.log("--- Credit card payment ---");
  const result1 = await checkout.checkout({
    amount: { amount: 149.99, currency: "USD" },
    customer,
    orderId: "ORD-001",
    paymentDetails: {
      cardNumber: "4532015112830366",  // valid Luhn
      expiry: "12/26",
      cvv: "123",
      cardholderName: "Alice Smith",
    },
  });

  // ── 2. Credit card — EU customer (3DS) ───────────────────────────────────
  console.log("\n--- Credit card — EU customer with 3DS ---");
  await checkout.checkout({
    amount: { amount: 89.00, currency: "USD" },
    customer: euCustomer,
    orderId: "ORD-002",
    paymentDetails: {
      cardNumber: "4532015112830366",
      expiry: "08/27",
      cvv: "456",
      cardholderName: "Hans Müller",
    },
  });

  // ── 3. Credit card — validation failure ──────────────────────────────────
  console.log("\n--- Credit card — invalid details ---");
  await checkout.checkout({
    amount: { amount: 50.00, currency: "USD" },
    customer,
    orderId: "ORD-003",
    paymentDetails: { cardNumber: "1234", expiry: "bad", cvv: "xx", cardholderName: "" },
  });

  // ── 4. Switch to PayPal ───────────────────────────────────────────────────
  console.log("\n--- Switch to PayPal ---");
  checkout.setStrategy(new PayPalStrategy());
  const result4 = await checkout.checkout({
    amount: { amount: 299.00, currency: "USD" },
    customer,
    orderId: "ORD-004",
    paymentDetails: { paypalEmail: "alice@paypal.com" },
  });

  // ── 5. Bank transfer ──────────────────────────────────────────────────────
  console.log("\n--- Bank transfer ---");
  checkout.setStrategy(new BankTransferStrategy());
  const result5 = await checkout.checkout({
    amount: { amount: 2500.00, currency: "USD" },
    customer,
    orderId: "ORD-005",
    paymentDetails: { routingNumber: "021000021", accountNumber: "123456789", accountType: "checking" },
  });

  // ── 6. Crypto payment ─────────────────────────────────────────────────────
  console.log("\n--- Cryptocurrency payment ---");
  checkout.setStrategy(new CryptoStrategy(["BTC", "ETH", "USDC"]));
  const result6 = await checkout.checkout({
    amount: { amount: 1000.00, currency: "USD" },
    customer,
    orderId: "ORD-006",
    paymentDetails: { coin: "ETH", walletAddress: "0x742d35Cc6634C0532925a3b8D4C9e8b3e8f5a1dB" },
  });

  // ── 7. Refund across strategies ──────────────────────────────────────────
  console.log("\n--- Refunds ---");
  if (result4) {
    checkout.setStrategy(new PayPalStrategy());
    const refund = await checkout.refund(result4.transactionId, { amount: 299.00, currency: "USD" }, "Customer request");
    console.log(`  Refund ${refund.success ? "success" : "failed"}: ${refund.estimatedArrival}`);
  }
  if (result6) {
    checkout.setStrategy(new CryptoStrategy());
    const refund = await checkout.refund(result6.transactionId, { amount: 1000.00, currency: "USD" }, "Wrong address");
    console.log(`  Refund result: ${refund.errorMessage ?? "OK"}`);
  }

  // ── 8. Fee comparison across strategies ──────────────────────────────────
  console.log("\n--- Fee comparison for $500 order ---");
  const amount: Money = { amount: 500.00, currency: "USD" };
  const strategies: PaymentStrategy[] = [
    new CreditCardStrategy(),
    new PayPalStrategy(),
    new BankTransferStrategy(),
    new CryptoStrategy(),
  ];
  for (const s of strategies) {
    const fee = s.calculateFee(amount);
    console.log(`  ${s.name.padEnd(16)} fee=$${fee.amount.toFixed(2).padStart(5)}  net=$${subtractFee(amount, fee).amount.toFixed(2)}`);
  }
}

main().catch(console.error);
