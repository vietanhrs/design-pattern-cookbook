// Observer — Real-time Stock Price Feed
//
// Problem: A financial data service publishes live price updates for equities.
// Multiple consumers (dashboard renderer, alert engine, portfolio P&L tracker,
// audit log) must each react independently to the same events.
//
// Rust angle: Box<dyn Observer> gives owned, type-erased observers stored in
// a Vec. For shared observers (referenced by multiple subjects) use
// Rc<dyn Observer> or Arc<dyn Observer>. Unsubscribing by ID requires each
// observer to carry a unique handle — shown here with a u64 ID.

use std::collections::HashMap;

// ── Event types ─────────────────────────────────────────────────────────────

#[derive(Debug, Clone)]
pub struct PriceEvent {
    pub symbol:    String,
    pub price:     f64,
    pub prev:      f64,
    pub volume:    u64,
    pub timestamp: u64, // epoch seconds (mocked)
}

impl PriceEvent {
    pub fn change_pct(&self) -> f64 {
        if self.prev == 0.0 { return 0.0; }
        (self.price - self.prev) / self.prev * 100.0
    }

    pub fn is_up(&self) -> bool   { self.price > self.prev }
    pub fn is_down(&self) -> bool { self.price < self.prev }
}

// ── Observer Trait ──────────────────────────────────────────────────────────

pub trait Observer {
    fn id(&self) -> u64;
    fn on_price_update(&mut self, event: &PriceEvent);
}

// ── Concrete Observers ──────────────────────────────────────────────────────

/// Renders price changes to the terminal (market data terminal simulation).
pub struct Dashboard {
    id:      u64,
    watched: Vec<String>,
}

impl Dashboard {
    pub fn new(id: u64, watched: &[&str]) -> Self {
        Dashboard { id, watched: watched.iter().map(|s| s.to_string()).collect() }
    }
}

impl Observer for Dashboard {
    fn id(&self) -> u64 { self.id }

    fn on_price_update(&mut self, e: &PriceEvent) {
        if !self.watched.is_empty() && !self.watched.contains(&e.symbol) { return; }
        let arrow = if e.is_up() { "▲" } else if e.is_down() { "▼" } else { "─" };
        println!(
            "  [Dashboard ] {:<6} {:>10.2}  {} {:.2}%  vol {:>10}",
            e.symbol, e.price, arrow, e.change_pct().abs(), e.volume
        );
    }
}

/// Fires alerts when prices cross configured thresholds.
pub struct AlertEngine {
    id:         u64,
    /// (symbol, threshold_price, alert_above: true = fire when price > threshold)
    rules:      Vec<(String, f64, bool)>,
    fired:      Vec<String>,
}

impl AlertEngine {
    pub fn new(id: u64) -> Self {
        AlertEngine { id, rules: Vec::new(), fired: Vec::new() }
    }

    pub fn add_rule(&mut self, symbol: &str, threshold: f64, alert_above: bool) {
        self.rules.push((symbol.to_string(), threshold, alert_above));
    }

    pub fn fired_alerts(&self) -> &[String] { &self.fired }
}

impl Observer for AlertEngine {
    fn id(&self) -> u64 { self.id }

    fn on_price_update(&mut self, e: &PriceEvent) {
        for (sym, threshold, above) in &self.rules {
            if sym != &e.symbol { continue; }
            let triggered = if *above { e.price > *threshold } else { e.price < *threshold };
            if triggered {
                let dir = if *above { "above" } else { "below" };
                let alert = format!(
                    "ALERT: {} crossed {} ${:.2} (now ${:.2})",
                    e.symbol, dir, threshold, e.price
                );
                println!("  [AlertEngine] {alert}");
                self.fired.push(alert);
            }
        }
    }
}

/// Tracks portfolio P&L in real time.
pub struct PortfolioTracker {
    id:         u64,
    holdings:   HashMap<String, (u32, f64)>, // symbol -> (shares, avg_cost)
    current:    HashMap<String, f64>,
}

impl PortfolioTracker {
    pub fn new(id: u64) -> Self {
        PortfolioTracker { id, holdings: HashMap::new(), current: HashMap::new() }
    }

    pub fn add_position(&mut self, symbol: &str, shares: u32, avg_cost: f64) {
        self.holdings.insert(symbol.to_string(), (shares, avg_cost));
    }

    pub fn total_pnl(&self) -> f64 {
        self.holdings.iter().map(|(sym, (shares, cost))| {
            let current = self.current.get(sym).copied().unwrap_or(*cost);
            (current - cost) * *shares as f64
        }).sum()
    }
}

impl Observer for PortfolioTracker {
    fn id(&self) -> u64 { self.id }

    fn on_price_update(&mut self, e: &PriceEvent) {
        if !self.holdings.contains_key(&e.symbol) { return; }
        self.current.insert(e.symbol.clone(), e.price);
        let pnl = self.total_pnl();
        let sign = if pnl >= 0.0 { "+" } else { "" };
        println!("  [Portfolio ] {} updated → total P&L: {sign}{pnl:.2}", e.symbol);
    }
}

/// Appends every tick to an immutable audit log.
pub struct AuditLog {
    id:      u64,
    entries: Vec<String>,
}

impl AuditLog {
    pub fn new(id: u64) -> Self { AuditLog { id, entries: Vec::new() } }
    pub fn len(&self) -> usize { self.entries.len() }
}

impl Observer for AuditLog {
    fn id(&self) -> u64 { self.id }

    fn on_price_update(&mut self, e: &PriceEvent) {
        self.entries.push(format!(
            "ts={} {} price={:.2} prev={:.2} vol={}",
            e.timestamp, e.symbol, e.price, e.prev, e.volume
        ));
    }
}

// ── Subject (Market Data Feed) ──────────────────────────────────────────────

pub struct MarketFeed {
    observers: Vec<Box<dyn Observer>>,
    prices:    HashMap<String, f64>,
    tick:      u64,
}

impl MarketFeed {
    pub fn new() -> Self {
        MarketFeed { observers: Vec::new(), prices: HashMap::new(), tick: 1_700_000_000 }
    }

    pub fn subscribe(&mut self, observer: Box<dyn Observer>) {
        println!("  Subscribed observer #{}", observer.id());
        self.observers.push(observer);
    }

    pub fn unsubscribe(&mut self, id: u64) {
        let before = self.observers.len();
        self.observers.retain(|o| o.id() != id);
        let removed = before - self.observers.len();
        println!("  Unsubscribed observer #{id} ({removed} removed)");
    }

    /// Publish a new price tick and notify all observers.
    pub fn publish(&mut self, symbol: &str, price: f64, volume: u64) {
        let prev = self.prices.get(symbol).copied().unwrap_or(price);
        self.prices.insert(symbol.to_string(), price);
        let event = PriceEvent {
            symbol: symbol.to_string(),
            price,
            prev,
            volume,
            timestamp: self.tick,
        };
        self.tick += 1;
        for observer in &mut self.observers {
            observer.on_price_update(&event);
        }
    }
}

fn main() {
    println!("=== Observer Pattern: Real-time Stock Price Feed ===\n");

    let mut feed = MarketFeed::new();

    // Wire up observers
    let dashboard = Box::new(Dashboard::new(1, &["AAPL", "GOOGL", "RUST"]));

    let mut alerts = AlertEngine::new(2);
    alerts.add_rule("AAPL",  185.0, true);  // fire if AAPL > $185
    alerts.add_rule("GOOGL", 140.0, false); // fire if GOOGL < $140

    let mut portfolio = PortfolioTracker::new(3);
    portfolio.add_position("AAPL",  100, 170.0);
    portfolio.add_position("GOOGL",  50, 145.0);

    let log = Box::new(AuditLog::new(4));

    feed.subscribe(dashboard);
    feed.subscribe(Box::new(alerts));
    feed.subscribe(Box::new(portfolio));
    feed.subscribe(log);

    println!("\n--- Opening bell ticks ---");
    feed.publish("AAPL",  178.50, 1_200_000);
    feed.publish("GOOGL", 142.30, 850_000);
    feed.publish("MSFT",  415.10, 990_000);

    println!("\n--- Intraday movement ---");
    feed.publish("AAPL",  183.75, 2_400_000);
    feed.publish("AAPL",  186.20, 3_100_000); // triggers alert
    feed.publish("GOOGL", 138.90, 1_200_000); // triggers alert
    feed.publish("GOOGL", 135.50, 1_800_000);

    println!("\n--- Unsubscribe dashboard (close terminal window) ---");
    feed.unsubscribe(1);

    println!("\n--- Ticks continue without dashboard ---");
    feed.publish("AAPL",  189.00, 2_800_000);
    feed.publish("GOOGL", 133.10, 1_600_000);

    // Retrieve log and alert counts by downcasting is not possible through
    // Box<dyn Observer> — to inspect results we read the structs directly before boxing.
    println!("\n--- Summary ---");
    // We already moved observers into the feed; use separate tracking vars below.
    // (In a real app you'd use Rc<RefCell<>> or message passing for external inspection.)
    println!("  Market feed tick count: {}", feed.tick - 1_700_000_000);
    println!("  Symbols tracked: {:?}", {
        let mut syms: Vec<&String> = feed.prices.keys().collect();
        syms.sort();
        syms
    });
}
