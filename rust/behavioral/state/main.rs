/// # State Pattern
///
/// Allows an object to alter its behavior when its internal state changes.
/// The object will appear to change its class.
///
/// ## Real-World Scenario: Order Processing System
/// An order goes through states: Pending → Confirmed → Shipped → Delivered
/// Each state has different allowed transitions and behaviors.

use std::fmt;

// ─── State Trait ─────────────────────────────────────────────────────────────

trait OrderState: fmt::Display {
    fn confirm(self: Box<Self>) -> Box<dyn OrderState>;
    fn ship(self: Box<Self>) -> Box<dyn OrderState>;
    fn deliver(self: Box<Self>) -> Box<dyn OrderState>;
    fn cancel(self: Box<Self>) -> Box<dyn OrderState>;
    fn status(&self) -> &str;
}

// ─── Concrete States ─────────────────────────────────────────────────────────

struct PendingState;
struct ConfirmedState;
struct ShippedState;
struct DeliveredState;
struct CancelledState;

impl fmt::Display for PendingState {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "Pending")
    }
}

impl OrderState for PendingState {
    fn confirm(self: Box<Self>) -> Box<dyn OrderState> {
        println!("  ✅ Order confirmed! Preparing for shipment...");
        Box::new(ConfirmedState)
    }

    fn ship(self: Box<Self>) -> Box<dyn OrderState> {
        println!("  ❌ Cannot ship: order not yet confirmed.");
        self
    }

    fn deliver(self: Box<Self>) -> Box<dyn OrderState> {
        println!("  ❌ Cannot deliver: order not yet shipped.");
        self
    }

    fn cancel(self: Box<Self>) -> Box<dyn OrderState> {
        println!("  🚫 Order cancelled from pending state.");
        Box::new(CancelledState)
    }

    fn status(&self) -> &str {
        "PENDING"
    }
}

impl fmt::Display for ConfirmedState {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "Confirmed")
    }
}

impl OrderState for ConfirmedState {
    fn confirm(self: Box<Self>) -> Box<dyn OrderState> {
        println!("  ⚠️  Order is already confirmed.");
        self
    }

    fn ship(self: Box<Self>) -> Box<dyn OrderState> {
        println!("  📦 Order shipped! Tracking number generated.");
        Box::new(ShippedState)
    }

    fn deliver(self: Box<Self>) -> Box<dyn OrderState> {
        println!("  ❌ Cannot deliver: order not yet shipped.");
        self
    }

    fn cancel(self: Box<Self>) -> Box<dyn OrderState> {
        println!("  🚫 Order cancelled. Refund initiated.");
        Box::new(CancelledState)
    }

    fn status(&self) -> &str {
        "CONFIRMED"
    }
}

impl fmt::Display for ShippedState {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "Shipped")
    }
}

impl OrderState for ShippedState {
    fn confirm(self: Box<Self>) -> Box<dyn OrderState> {
        println!("  ⚠️  Order already past confirmation stage.");
        self
    }

    fn ship(self: Box<Self>) -> Box<dyn OrderState> {
        println!("  ⚠️  Order is already shipped.");
        self
    }

    fn deliver(self: Box<Self>) -> Box<dyn OrderState> {
        println!("  🎉 Order delivered successfully!");
        Box::new(DeliveredState)
    }

    fn cancel(self: Box<Self>) -> Box<dyn OrderState> {
        println!("  ❌ Cannot cancel: order already shipped. Please initiate a return.");
        self
    }

    fn status(&self) -> &str {
        "SHIPPED"
    }
}

impl fmt::Display for DeliveredState {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "Delivered")
    }
}

impl OrderState for DeliveredState {
    fn confirm(self: Box<Self>) -> Box<dyn OrderState> {
        println!("  ⚠️  Order already delivered.");
        self
    }

    fn ship(self: Box<Self>) -> Box<dyn OrderState> {
        println!("  ⚠️  Order already delivered.");
        self
    }

    fn deliver(self: Box<Self>) -> Box<dyn OrderState> {
        println!("  ⚠️  Order already delivered.");
        self
    }

    fn cancel(self: Box<Self>) -> Box<dyn OrderState> {
        println!("  ❌ Cannot cancel delivered order. Please initiate a return.");
        self
    }

    fn status(&self) -> &str {
        "DELIVERED"
    }
}

impl fmt::Display for CancelledState {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "Cancelled")
    }
}

impl OrderState for CancelledState {
    fn confirm(self: Box<Self>) -> Box<dyn OrderState> {
        println!("  ❌ Cannot confirm: order is cancelled.");
        self
    }
    fn ship(self: Box<Self>) -> Box<dyn OrderState> {
        println!("  ❌ Cannot ship: order is cancelled.");
        self
    }
    fn deliver(self: Box<Self>) -> Box<dyn OrderState> {
        println!("  ❌ Cannot deliver: order is cancelled.");
        self
    }
    fn cancel(self: Box<Self>) -> Box<dyn OrderState> {
        println!("  ⚠️  Order is already cancelled.");
        self
    }
    fn status(&self) -> &str {
        "CANCELLED"
    }
}

// ─── Context ─────────────────────────────────────────────────────────────────

/// The Order struct holds the current state as a trait object.
/// State transitions consume the old state (Box<Self>) and return a new one,
/// leveraging Rust's ownership to ensure no invalid state references exist.
struct Order {
    id: String,
    state: Option<Box<dyn OrderState>>,
}

impl Order {
    fn new(id: &str) -> Self {
        println!("📋 Created order #{}", id);
        Order {
            id: id.to_string(),
            state: Some(Box::new(PendingState)),
        }
    }

    fn confirm(&mut self) {
        println!("[Order #{}] Attempting to confirm...", self.id);
        if let Some(state) = self.state.take() {
            self.state = Some(state.confirm());
        }
    }

    fn ship(&mut self) {
        println!("[Order #{}] Attempting to ship...", self.id);
        if let Some(state) = self.state.take() {
            self.state = Some(state.ship());
        }
    }

    fn deliver(&mut self) {
        println!("[Order #{}] Attempting to deliver...", self.id);
        if let Some(state) = self.state.take() {
            self.state = Some(state.deliver());
        }
    }

    fn cancel(&mut self) {
        println!("[Order #{}] Attempting to cancel...", self.id);
        if let Some(state) = self.state.take() {
            self.state = Some(state.cancel());
        }
    }

    fn status(&self) -> &str {
        self.state.as_ref().map_or("UNKNOWN", |s| s.status())
    }
}

// ─── Demo ────────────────────────────────────────────────────────────────────

fn main() {
    println!("=== State Pattern: Order Processing ===\n");

    // Happy path: Pending → Confirmed → Shipped → Delivered
    let mut order = Order::new("1001");
    println!("  Status: {}\n", order.status());

    order.confirm();
    println!("  Status: {}\n", order.status());

    order.ship();
    println!("  Status: {}\n", order.status());

    order.deliver();
    println!("  Status: {}\n", order.status());

    // Try invalid transition on delivered order
    order.cancel();
    println!("  Status: {}\n", order.status());

    println!("─────────────────────────────────────────\n");

    // Cancel path: Pending → Cancel
    let mut order2 = Order::new("1002");
    order2.cancel();
    println!("  Status: {}\n", order2.status());

    // Try to confirm cancelled order
    order2.confirm();
    println!("  Status: {}", order2.status());
}
