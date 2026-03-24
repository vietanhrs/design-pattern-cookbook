/**
 * Facade Pattern — E-Commerce Order Checkout
 *
 * Problem: Processing an order involves multiple complex subsystems:
 * inventory checks, payment processing, order persistence, email notifications,
 * loyalty points, and shipping label generation. Client code that orchestrates
 * all these directly becomes bloated and tightly coupled.
 *
 * Solution: A CheckoutFacade provides a simplified interface that coordinates
 * all subsystems. Clients call one method; the facade handles the orchestration.
 */

// ── Subsystem 1: Inventory ────────────────────────────────────────────────────

class InventoryService {
  private stock = new Map<string, number>([
    ["PROD-001", 50],
    ["PROD-002", 3],
    ["PROD-003", 0],
    ["PROD-004", 100],
  ]);

  async checkAvailability(productId: string, quantity: number): Promise<boolean> {
    const available = this.stock.get(productId) ?? 0;
    console.log(`  [Inventory] ${productId}: ${available} in stock, need ${quantity}`);
    return available >= quantity;
  }

  async reserveItems(productId: string, quantity: number): Promise<string> {
    const current = this.stock.get(productId) ?? 0;
    this.stock.set(productId, current - quantity);
    const reservationId = `RES-${Math.random().toString(36).slice(2, 8).toUpperCase()}`;
    console.log(`  [Inventory] Reserved ${quantity}x ${productId} (reservation: ${reservationId})`);
    return reservationId;
  }

  async releaseReservation(reservationId: string): Promise<void> {
    console.log(`  [Inventory] Released reservation ${reservationId}`);
  }
}

// ── Subsystem 2: Payment ──────────────────────────────────────────────────────

class PaymentService {
  async authorize(
    paymentToken: string,
    amountCents: number,
    currency: string
  ): Promise<{ authCode: string; transactionId: string }> {
    if (paymentToken === "invalid_token") {
      throw new Error("Payment authorization failed: invalid card");
    }
    const authCode = `AUTH-${Math.random().toString(36).slice(2, 8).toUpperCase()}`;
    const transactionId = `TXN-${Date.now()}`;
    console.log(`  [Payment] Authorized ${amountCents / 100} ${currency} | auth: ${authCode}`);
    return { authCode, transactionId };
  }

  async capture(authCode: string, transactionId: string): Promise<void> {
    console.log(`  [Payment] Captured auth ${authCode} | txn: ${transactionId}`);
  }

  async void(authCode: string): Promise<void> {
    console.log(`  [Payment] Voided auth ${authCode}`);
  }
}

// ── Subsystem 3: Order Repository ─────────────────────────────────────────────

interface OrderRecord {
  orderId: string;
  customerId: string;
  items: Array<{ productId: string; quantity: number; unitPrice: number }>;
  totalCents: number;
  status: "pending" | "confirmed" | "shipped" | "cancelled";
  transactionId: string;
  createdAt: Date;
}

class OrderRepository {
  private orders = new Map<string, OrderRecord>();

  async create(order: Omit<OrderRecord, "orderId" | "createdAt">): Promise<OrderRecord> {
    const orderId = `ORD-${Date.now()}-${Math.random().toString(36).slice(2, 5).toUpperCase()}`;
    const record: OrderRecord = { ...order, orderId, createdAt: new Date() };
    this.orders.set(orderId, record);
    console.log(`  [OrderDB] Created order ${orderId}`);
    return record;
  }

  async updateStatus(orderId: string, status: OrderRecord["status"]): Promise<void> {
    const order = this.orders.get(orderId);
    if (order) {
      order.status = status;
      console.log(`  [OrderDB] Updated ${orderId} status → ${status}`);
    }
  }

  async findById(orderId: string): Promise<OrderRecord | null> {
    return this.orders.get(orderId) ?? null;
  }
}

// ── Subsystem 4: Email ────────────────────────────────────────────────────────

class EmailService {
  async sendOrderConfirmation(
    email: string,
    orderId: string,
    totalCents: number
  ): Promise<void> {
    console.log(`  [Email] Confirmation sent to ${email}: Order ${orderId} = $${(totalCents / 100).toFixed(2)}`);
  }

  async sendOrderFailure(email: string, reason: string): Promise<void> {
    console.log(`  [Email] Failure notice sent to ${email}: ${reason}`);
  }
}

// ── Subsystem 5: Loyalty Points ───────────────────────────────────────────────

class LoyaltyService {
  private balances = new Map<string, number>();

  async awardPoints(customerId: string, amountCents: number): Promise<number> {
    // 1 point per dollar spent
    const points = Math.floor(amountCents / 100);
    const current = this.balances.get(customerId) ?? 0;
    this.balances.set(customerId, current + points);
    console.log(`  [Loyalty] Awarded ${points} points to ${customerId} (total: ${current + points})`);
    return points;
  }

  async getBalance(customerId: string): Promise<number> {
    return this.balances.get(customerId) ?? 0;
  }
}

// ── Subsystem 6: Shipping ─────────────────────────────────────────────────────

class ShippingService {
  async createLabel(
    orderId: string,
    address: string
  ): Promise<{ trackingNumber: string; labelUrl: string }> {
    const trackingNumber = `1Z${Math.random().toString(36).slice(2, 12).toUpperCase()}`;
    console.log(`  [Shipping] Label created for ${orderId} → ${address} | tracking: ${trackingNumber}`);
    return {
      trackingNumber,
      labelUrl: `https://shipping.example.com/labels/${trackingNumber}.pdf`,
    };
  }
}

// ── Facade ────────────────────────────────────────────────────────────────────

interface CheckoutRequest {
  customerId: string;
  customerEmail: string;
  shippingAddress: string;
  paymentToken: string;
  items: Array<{ productId: string; quantity: number; unitPrice: number }>;
}

interface CheckoutResult {
  success: boolean;
  orderId?: string;
  trackingNumber?: string;
  totalCents?: number;
  pointsEarned?: number;
  error?: string;
}

class CheckoutFacade {
  // The facade owns and coordinates all subsystems
  private readonly inventory = new InventoryService();
  private readonly payment = new PaymentService();
  private readonly orderRepo = new OrderRepository();
  private readonly email = new EmailService();
  private readonly loyalty = new LoyaltyService();
  private readonly shipping = new ShippingService();

  async checkout(request: CheckoutRequest): Promise<CheckoutResult> {
    console.log(`\n[Checkout] Starting checkout for customer ${request.customerId}`);
    const totalCents = request.items.reduce((sum, i) => sum + i.unitPrice * i.quantity, 0);
    const reservations: string[] = [];
    let authCode: string | null = null;
    let transactionId: string | null = null;

    try {
      // Step 1: Check and reserve inventory for all items
      console.log("\n[Checkout] Step 1/6: Checking inventory...");
      for (const item of request.items) {
        const available = await this.inventory.checkAvailability(item.productId, item.quantity);
        if (!available) {
          return { success: false, error: `Product ${item.productId} is out of stock` };
        }
      }
      for (const item of request.items) {
        const resId = await this.inventory.reserveItems(item.productId, item.quantity);
        reservations.push(resId);
      }

      // Step 2: Authorize payment
      console.log("\n[Checkout] Step 2/6: Authorizing payment...");
      const auth = await this.payment.authorize(request.paymentToken, totalCents, "USD");
      authCode = auth.authCode;
      transactionId = auth.transactionId;

      // Step 3: Create order record
      console.log("\n[Checkout] Step 3/6: Creating order record...");
      const order = await this.orderRepo.create({
        customerId: request.customerId,
        items: request.items,
        totalCents,
        status: "pending",
        transactionId,
      });

      // Step 4: Capture payment
      console.log("\n[Checkout] Step 4/6: Capturing payment...");
      await this.payment.capture(authCode, transactionId);
      await this.orderRepo.updateStatus(order.orderId, "confirmed");

      // Step 5: Create shipping label
      console.log("\n[Checkout] Step 5/6: Creating shipping label...");
      const { trackingNumber } = await this.shipping.createLabel(order.orderId, request.shippingAddress);
      await this.orderRepo.updateStatus(order.orderId, "shipped");

      // Step 6: Send confirmation + award loyalty points (non-critical, run in parallel)
      console.log("\n[Checkout] Step 6/6: Sending confirmation & awarding points...");
      const [pointsEarned] = await Promise.all([
        this.loyalty.awardPoints(request.customerId, totalCents),
        this.email.sendOrderConfirmation(request.customerEmail, order.orderId, totalCents),
      ]);

      console.log(`\n[Checkout] SUCCESS — Order ${order.orderId} completed`);
      return {
        success: true,
        orderId: order.orderId,
        trackingNumber,
        totalCents,
        pointsEarned,
      };
    } catch (error) {
      // Compensating transactions: roll back what we can
      console.log("\n[Checkout] ROLLING BACK due to error:", (error as Error).message);
      for (const resId of reservations) {
        await this.inventory.releaseReservation(resId);
      }
      if (authCode) {
        await this.payment.void(authCode);
      }
      await this.email.sendOrderFailure(request.customerEmail, (error as Error).message);
      return { success: false, error: (error as Error).message };
    }
  }
}

// ── Demo ─────────────────────────────────────────────────────────────────────

async function main() {
  const facade = new CheckoutFacade();

  // Successful checkout
  const result1 = await facade.checkout({
    customerId: "CUST-001",
    customerEmail: "alice@example.com",
    shippingAddress: "123 Main St, Portland, OR 97201",
    paymentToken: "tok_visa_4242",
    items: [
      { productId: "PROD-001", quantity: 2, unitPrice: 2999 },
      { productId: "PROD-004", quantity: 1, unitPrice: 4999 },
    ],
  });
  console.log("\n=== Result 1:", JSON.stringify(result1, null, 2));

  // Out-of-stock item
  console.log("\n" + "─".repeat(50));
  const result2 = await facade.checkout({
    customerId: "CUST-002",
    customerEmail: "bob@example.com",
    shippingAddress: "456 Oak Ave, Seattle, WA 98101",
    paymentToken: "tok_mastercard_5555",
    items: [{ productId: "PROD-003", quantity: 1, unitPrice: 1999 }],
  });
  console.log("\n=== Result 2:", JSON.stringify(result2, null, 2));

  // Payment failure
  console.log("\n" + "─".repeat(50));
  const result3 = await facade.checkout({
    customerId: "CUST-003",
    customerEmail: "charlie@example.com",
    shippingAddress: "789 Pine Rd, Austin, TX 78701",
    paymentToken: "invalid_token",
    items: [{ productId: "PROD-001", quantity: 1, unitPrice: 2999 }],
  });
  console.log("\n=== Result 3:", JSON.stringify(result3, null, 2));
}

main().catch(console.error);
