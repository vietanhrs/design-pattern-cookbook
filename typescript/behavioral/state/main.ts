/**
 * State Pattern — E-Commerce Order Lifecycle
 *
 * Problem: An e-commerce order progresses through states: Draft → Confirmed →
 * Processing → Shipped → Delivered, with possible transitions to Cancelled or
 * Refunded. Each state permits different actions (cancel is valid in Draft but
 * not after shipping; refund is valid after delivery). Using a nested if/switch
 * chain for state-dependent behaviour becomes unmaintainable as new states are
 * added and transition rules evolve.
 *
 * Solution: Each order state is a class implementing the OrderState interface.
 * The Order (Context) delegates every action to the current state object.
 * States trigger transitions by calling order.transitionTo(). Adding a new
 * state or changing a transition only touches the relevant state class.
 */

// ── Supporting types ──────────────────────────────────────────────────────────

interface OrderItem {
  sku: string;
  name: string;
  quantity: number;
  unitPrice: number;
}

interface ShippingInfo {
  carrier: string;
  trackingNumber: string;
  estimatedDelivery: Date;
}

type OrderStateName =
  | "draft"
  | "confirmed"
  | "processing"
  | "shipped"
  | "delivered"
  | "cancelled"
  | "refunded";

// ── State interface ───────────────────────────────────────────────────────────

interface OrderState {
  readonly name: OrderStateName;

  // Actions — each state decides whether the action is valid
  confirm(order: Order): void;
  pay(order: Order): void;
  process(order: Order): void;
  ship(order: Order, info: ShippingInfo): void;
  deliver(order: Order): void;
  cancel(order: Order, reason: string): void;
  refund(order: Order, reason: string): void;
}

// ── Context — Order ───────────────────────────────────────────────────────────

class Order {
  readonly id: string;
  readonly items: OrderItem[];
  readonly createdAt = new Date();
  private _state: OrderState;
  private _history: Array<{ state: OrderStateName; at: Date; note?: string }> = [];
  shippingInfo?: ShippingInfo;
  paidAt?: Date;
  cancelReason?: string;
  refundReason?: string;

  constructor(id: string, items: OrderItem[]) {
    this.id = id;
    this.items = items;
    this._state = new DraftState();
    this._history.push({ state: this._state.name, at: new Date() });
    console.log(`[Order ${this.id}] Created in state: ${this._state.name}`);
  }

  // Called by state objects to trigger a transition
  transitionTo(state: OrderState, note?: string): void {
    const from = this._state.name;
    this._state = state;
    this._history.push({ state: state.name, at: new Date(), note });
    console.log(`[Order ${this.id}] ${from} → ${state.name}${note ? ` (${note})` : ""}`);
  }

  // Delegate all actions to the current state
  confirm()                            { this._state.confirm(this); }
  pay()                                { this._state.pay(this); }
  process()                            { this._state.process(this); }
  ship(info: ShippingInfo)             { this._state.ship(this, info); }
  deliver()                            { this._state.deliver(this); }
  cancel(reason: string)               { this._state.cancel(this, reason); }
  refund(reason: string)               { this._state.refund(this, reason); }

  get stateName(): OrderStateName      { return this._state.name; }
  get total(): number                  { return this.items.reduce((s, i) => s + i.quantity * i.unitPrice, 0); }

  printHistory(): void {
    console.log(`\n[Order ${this.id}] History:`);
    this._history.forEach(({ state, at, note }) => {
      const ts = at.toISOString().replace("T", " ").slice(0, 19);
      console.log(`  ${ts}  ${state.padEnd(12)}${note ? ` — ${note}` : ""}`);
    });
    console.log(`  Total: $${this.total.toFixed(2)}`);
  }
}

// ── Concrete States ───────────────────────────────────────────────────────────

function invalidTransition(state: OrderStateName, action: string): void {
  console.log(`  [!] Cannot '${action}' — order is currently in state '${state}'`);
}

class DraftState implements OrderState {
  readonly name: OrderStateName = "draft";

  confirm(order: Order): void {
    order.transitionTo(new ConfirmedState());
    console.log(`  Confirmation email sent for order ${order.id}`);
  }

  pay(order: Order): void {
    // Must be confirmed before payment
    console.log(`  [!] Order must be confirmed before payment`);
  }

  process(order: Order): void { invalidTransition(this.name, "process"); }
  ship(order: Order): void    { invalidTransition(this.name, "ship"); }
  deliver(order: Order): void { invalidTransition(this.name, "deliver"); }

  cancel(order: Order, reason: string): void {
    order.cancelReason = reason;
    order.transitionTo(new CancelledState(), reason);
    console.log(`  Draft order cancelled — no charges applied`);
  }

  refund(order: Order): void { invalidTransition(this.name, "refund"); }
}

class ConfirmedState implements OrderState {
  readonly name: OrderStateName = "confirmed";

  confirm(order: Order): void { console.log(`  [!] Order ${order.id} already confirmed`); }

  pay(order: Order): void {
    order.paidAt = new Date();
    order.transitionTo(new ProcessingState());
    console.log(`  Payment of $${order.total.toFixed(2)} captured for order ${order.id}`);
  }

  process(order: Order): void { invalidTransition(this.name, "process"); }
  ship(order: Order): void    { invalidTransition(this.name, "ship"); }
  deliver(order: Order): void { invalidTransition(this.name, "deliver"); }

  cancel(order: Order, reason: string): void {
    order.cancelReason = reason;
    order.transitionTo(new CancelledState(), reason);
    console.log(`  Confirmed order cancelled — payment pre-auth voided`);
  }

  refund(order: Order): void { invalidTransition(this.name, "refund"); }
}

class ProcessingState implements OrderState {
  readonly name: OrderStateName = "processing";

  confirm(order: Order): void { invalidTransition(this.name, "confirm"); }
  pay(order: Order): void     { console.log(`  [!] Order ${order.id} already paid`); }

  process(order: Order): void {
    console.log(`  [!] Order ${order.id} already being processed`);
  }

  ship(order: Order, info: ShippingInfo): void {
    order.shippingInfo = info;
    order.transitionTo(new ShippedState(), `${info.carrier} ${info.trackingNumber}`);
    console.log(`  Shipping notification sent — track via ${info.carrier}: ${info.trackingNumber}`);
  }

  cancel(order: Order, reason: string): void {
    order.cancelReason = reason;
    order.transitionTo(new CancelledState(), reason);
    console.log(`  Processing order cancelled — initiating refund of $${order.total.toFixed(2)}`);
  }

  deliver(order: Order): void { invalidTransition(this.name, "deliver"); }
  refund(order: Order): void  { invalidTransition(this.name, "refund"); }
}

class ShippedState implements OrderState {
  readonly name: OrderStateName = "shipped";

  confirm(order: Order): void { invalidTransition(this.name, "confirm"); }
  pay(order: Order): void     { invalidTransition(this.name, "pay"); }
  process(order: Order): void { invalidTransition(this.name, "process"); }
  ship(order: Order): void    { console.log(`  [!] Order ${order.id} already shipped`); }

  deliver(order: Order): void {
    order.transitionTo(new DeliveredState());
    console.log(`  Delivery confirmed for order ${order.id} — customer notified`);
  }

  cancel(order: Order, reason: string): void {
    // Can request cancellation but it's now an interception request
    order.cancelReason = reason;
    order.transitionTo(new CancelledState(), `Intercept requested: ${reason}`);
    console.log(`  Intercept request submitted to ${order.shippingInfo?.carrier ?? "carrier"}`);
  }

  refund(order: Order): void { invalidTransition(this.name, "refund"); }
}

class DeliveredState implements OrderState {
  readonly name: OrderStateName = "delivered";

  confirm(order: Order): void { invalidTransition(this.name, "confirm"); }
  pay(order: Order): void     { invalidTransition(this.name, "pay"); }
  process(order: Order): void { invalidTransition(this.name, "process"); }
  ship(order: Order): void    { invalidTransition(this.name, "ship"); }

  deliver(order: Order): void { console.log(`  [!] Order ${order.id} already delivered`); }

  cancel(order: Order, reason: string): void {
    console.log(`  [!] Cannot cancel delivered order — use refund instead`);
  }

  refund(order: Order, reason: string): void {
    order.refundReason = reason;
    order.transitionTo(new RefundedState(), reason);
    console.log(`  Refund of $${order.total.toFixed(2)} initiated — 3-5 business days`);
  }
}

class CancelledState implements OrderState {
  readonly name: OrderStateName = "cancelled";

  confirm(order: Order): void { console.log(`  [!] Cannot reactivate cancelled order ${order.id}`); }
  pay(order: Order): void     { invalidTransition(this.name, "pay"); }
  process(order: Order): void { invalidTransition(this.name, "process"); }
  ship(order: Order): void    { invalidTransition(this.name, "ship"); }
  deliver(order: Order): void { invalidTransition(this.name, "deliver"); }
  cancel(order: Order): void  { console.log(`  [!] Order ${order.id} already cancelled`); }
  refund(order: Order): void  { invalidTransition(this.name, "refund"); }
}

class RefundedState implements OrderState {
  readonly name: OrderStateName = "refunded";

  confirm(order: Order): void { invalidTransition(this.name, "confirm"); }
  pay(order: Order): void     { invalidTransition(this.name, "pay"); }
  process(order: Order): void { invalidTransition(this.name, "process"); }
  ship(order: Order): void    { invalidTransition(this.name, "ship"); }
  deliver(order: Order): void { invalidTransition(this.name, "deliver"); }
  cancel(order: Order): void  { invalidTransition(this.name, "cancel"); }
  refund(order: Order): void  { console.log(`  [!] Order ${order.id} already refunded`); }
}

// ── Demo ─────────────────────────────────────────────────────────────────────

function main() {
  const items: OrderItem[] = [
    { sku: "LAPTOP-001", name: "ThinkPad X1 Carbon",   quantity: 1, unitPrice: 1299.99 },
    { sku: "MOUSE-007",  name: "MX Master 3 Mouse",    quantity: 1, unitPrice:   99.99 },
    { sku: "BAG-004",    name: "Targus Laptop Bag",     quantity: 1, unitPrice:   49.99 },
  ];

  console.log("=== E-Commerce Order Lifecycle — State Pattern ===\n");

  // ── Happy path ──────────────────────────────────────────────────────────────
  console.log("--- Happy path: Draft → Delivered ---");
  const order1 = new Order("ORD-2024-0001", items);
  order1.confirm();
  order1.pay();
  order1.process();   // invalid — processing starts automatically on pay
  order1.ship({
    carrier: "FedEx",
    trackingNumber: "7489236498723",
    estimatedDelivery: new Date(Date.now() + 3 * 86400_000),
  });
  order1.deliver();
  order1.printHistory();

  // ── Early cancellation ──────────────────────────────────────────────────────
  console.log("\n--- Draft cancellation ---");
  const order2 = new Order("ORD-2024-0002", items.slice(0, 1));
  order2.cancel("Customer changed mind");
  order2.confirm(); // should fail
  order2.printHistory();

  // ── Refund after delivery ───────────────────────────────────────────────────
  console.log("\n--- Post-delivery refund ---");
  const order3 = new Order("ORD-2024-0003", items.slice(1));
  order3.confirm();
  order3.pay();
  order3.ship({
    carrier: "UPS",
    trackingNumber: "1Z999AA10123456784",
    estimatedDelivery: new Date(Date.now() + 2 * 86400_000),
  });
  order3.deliver();
  order3.refund("Item arrived damaged");
  order3.refund("Already refunded");  // should fail
  order3.printHistory();

  // ── Invalid transitions demonstrate guard rails ─────────────────────────────
  console.log("\n--- Invalid transition attempts ---");
  const order4 = new Order("ORD-2024-0004", items);
  order4.pay();         // must confirm first
  order4.ship({ carrier: "DHL", trackingNumber: "X", estimatedDelivery: new Date() });
  order4.confirm();
  order4.deliver();     // not yet shipped
}

main();
