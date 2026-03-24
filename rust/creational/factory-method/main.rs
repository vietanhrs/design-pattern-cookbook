// Factory Method Pattern — Payment Gateway System
//
// Problem: An e-commerce platform must support multiple payment processors
// (Stripe, PayPal, Crypto). The platform shouldn't be coupled to concrete
// processor types — new processors should be addable without changing core logic.
//
// Rust angle: The factory method is a trait method. Concrete "creator" structs
// implement the trait and return Box<dyn PaymentProcessor>. Since Rust has no
// class hierarchy, we use a trait for both the factory role and the product role.

use std::collections::HashMap;

// ── Result type for payment operations ───────────────────────────────────────

#[derive(Debug)]
pub struct PaymentResult {
    pub transaction_id: String,
    pub amount_charged: f64,
    pub currency: String,
    pub status: PaymentStatus,
    pub metadata: HashMap<String, String>,
}

#[derive(Debug, PartialEq)]
pub enum PaymentStatus {
    Succeeded,
    Pending,
    Failed(String),
}

// ── Product trait — PaymentProcessor ────────────────────────────────────────

pub trait PaymentProcessor {
    fn name(&self) -> &str;

    /// Validate the payment method before charging
    fn validate(&self, amount: f64, currency: &str) -> Result<(), String>;

    /// Process a payment; returns a result with transaction details
    fn charge(&self, amount: f64, currency: &str, description: &str)
        -> Result<PaymentResult, String>;

    /// Refund a previous transaction
    fn refund(&self, transaction_id: &str, amount: f64) -> Result<(), String>;

    /// Supported currencies for this processor
    fn supported_currencies(&self) -> &[&str];
}

// ── Concrete Product: Stripe ─────────────────────────────────────────────────

pub struct StripeProcessor {
    api_key: String,
    test_mode: bool,
}

impl StripeProcessor {
    fn new(api_key: &str, test_mode: bool) -> Self {
        StripeProcessor { api_key: api_key.to_string(), test_mode }
    }
}

impl PaymentProcessor for StripeProcessor {
    fn name(&self) -> &str { "Stripe" }

    fn validate(&self, amount: f64, currency: &str) -> Result<(), String> {
        if amount <= 0.0 { return Err("Amount must be positive".into()); }
        if amount < 0.50 { return Err("Stripe minimum charge is $0.50".into()); }
        if !self.supported_currencies().contains(&currency) {
            return Err(format!("Stripe does not support currency: {}", currency));
        }
        Ok(())
    }

    fn charge(&self, amount: f64, currency: &str, description: &str)
        -> Result<PaymentResult, String>
    {
        self.validate(amount, currency)?;
        let mode = if self.test_mode { "test" } else { "live" };
        println!("[Stripe/{}] Charging ${:.2} {} — {}", mode, amount, currency, description);
        println!("[Stripe] API key: {}...", &self.api_key[..8]);

        let mut meta = HashMap::new();
        meta.insert("processor".into(), "stripe".into());
        meta.insert("mode".into(), mode.into());

        Ok(PaymentResult {
            transaction_id: format!("ch_stripe_{}", pseudo_random_id()),
            amount_charged: amount,
            currency: currency.to_string(),
            status: PaymentStatus::Succeeded,
            metadata: meta,
        })
    }

    fn refund(&self, transaction_id: &str, amount: f64) -> Result<(), String> {
        println!("[Stripe] Refunding ${:.2} for txn {}", amount, transaction_id);
        Ok(())
    }

    fn supported_currencies(&self) -> &[&str] {
        &["USD", "EUR", "GBP", "JPY", "CAD", "AUD"]
    }
}

// ── Concrete Product: PayPal ─────────────────────────────────────────────────

pub struct PayPalProcessor {
    client_id: String,
    sandbox: bool,
}

impl PayPalProcessor {
    fn new(client_id: &str, sandbox: bool) -> Self {
        PayPalProcessor { client_id: client_id.to_string(), sandbox }
    }
}

impl PaymentProcessor for PayPalProcessor {
    fn name(&self) -> &str { "PayPal" }

    fn validate(&self, amount: f64, currency: &str) -> Result<(), String> {
        if amount <= 0.0 { return Err("Amount must be positive".into()); }
        if !self.supported_currencies().contains(&currency) {
            return Err(format!("PayPal does not support currency: {}", currency));
        }
        Ok(())
    }

    fn charge(&self, amount: f64, currency: &str, description: &str)
        -> Result<PaymentResult, String>
    {
        self.validate(amount, currency)?;
        let env = if self.sandbox { "sandbox" } else { "production" };
        println!("[PayPal/{}] Creating order ${:.2} {} — {}", env, amount, currency, description);
        println!("[PayPal] Client: {}...", &self.client_id[..6]);

        let mut meta = HashMap::new();
        meta.insert("processor".into(), "paypal".into());
        meta.insert("environment".into(), env.into());

        Ok(PaymentResult {
            transaction_id: format!("PAY-{}", pseudo_random_id().to_uppercase()),
            amount_charged: amount,
            currency: currency.to_string(),
            status: PaymentStatus::Pending, // PayPal often needs buyer confirmation
            metadata: meta,
        })
    }

    fn refund(&self, transaction_id: &str, amount: f64) -> Result<(), String> {
        println!("[PayPal] Issuing refund ${:.2} for {}", amount, transaction_id);
        Ok(())
    }

    fn supported_currencies(&self) -> &[&str] {
        &["USD", "EUR", "GBP", "CAD", "AUD", "MXN", "BRL"]
    }
}

// ── Concrete Product: Crypto (Lightning / on-chain) ─────────────────────────

pub struct CryptoProcessor {
    wallet_address: String,
    network: String,
}

impl CryptoProcessor {
    fn new(wallet_address: &str, network: &str) -> Self {
        CryptoProcessor {
            wallet_address: wallet_address.to_string(),
            network: network.to_string(),
        }
    }
}

impl PaymentProcessor for CryptoProcessor {
    fn name(&self) -> &str { "Crypto" }

    fn validate(&self, amount: f64, currency: &str) -> Result<(), String> {
        if amount <= 0.0 { return Err("Amount must be positive".into()); }
        if !self.supported_currencies().contains(&currency) {
            return Err(format!("Crypto processor does not support: {}", currency));
        }
        Ok(())
    }

    fn charge(&self, amount: f64, currency: &str, description: &str)
        -> Result<PaymentResult, String>
    {
        self.validate(amount, currency)?;
        println!("[Crypto/{}] Broadcasting {:.8} {} to {}",
            self.network, amount, currency, &self.wallet_address[..10]);
        println!("[Crypto] Memo: {}", description);

        let mut meta = HashMap::new();
        meta.insert("network".into(), self.network.clone());
        meta.insert("wallet".into(), self.wallet_address.clone());

        Ok(PaymentResult {
            transaction_id: format!("0x{}", pseudo_random_id()),
            amount_charged: amount,
            currency: currency.to_string(),
            status: PaymentStatus::Pending, // needs block confirmations
            metadata: meta,
        })
    }

    fn refund(&self, _transaction_id: &str, _amount: f64) -> Result<(), String> {
        // Blockchain transactions are irreversible — refunds require a new tx
        Err("Crypto payments are irreversible. Issue a new payment to refund.".into())
    }

    fn supported_currencies(&self) -> &[&str] {
        &["BTC", "ETH", "USDC", "USDT"]
    }
}

// ── Factory trait (the "Creator") ────────────────────────────────────────────
// Each implementor is a factory that knows how to configure and create
// a specific processor. This keeps instantiation logic encapsulated.

pub trait PaymentGatewayFactory {
    /// The factory method — subclasses decide which concrete product to create.
    fn create_processor(&self) -> Box<dyn PaymentProcessor>;

    /// Template method: create processor, then log its supported currencies.
    fn setup_and_describe(&self) {
        let processor = self.create_processor();
        println!(
            "Initialized '{}' gateway. Supported currencies: {:?}",
            processor.name(),
            processor.supported_currencies()
        );
    }
}

pub struct StripeGatewayFactory { api_key: String }
pub struct PayPalGatewayFactory { client_id: String }
pub struct CryptoGatewayFactory { wallet: String, network: String }

impl PaymentGatewayFactory for StripeGatewayFactory {
    fn create_processor(&self) -> Box<dyn PaymentProcessor> {
        Box::new(StripeProcessor::new(&self.api_key, true))
    }
}

impl PaymentGatewayFactory for PayPalGatewayFactory {
    fn create_processor(&self) -> Box<dyn PaymentProcessor> {
        Box::new(PayPalProcessor::new(&self.client_id, true))
    }
}

impl PaymentGatewayFactory for CryptoGatewayFactory {
    fn create_processor(&self) -> Box<dyn PaymentProcessor> {
        Box::new(CryptoProcessor::new(&self.wallet, &self.network))
    }
}

// ── Client code ──────────────────────────────────────────────────────────────

fn process_order(processor: &dyn PaymentProcessor, amount: f64, currency: &str) {
    println!("\n--- Processing order via {} ---", processor.name());
    match processor.charge(amount, currency, "Order #12345") {
        Ok(result) => {
            println!("  Transaction ID: {}", result.transaction_id);
            println!("  Status: {:?}", result.status);
        }
        Err(e) => println!("  Payment failed: {}", e),
    }
}

fn pseudo_random_id() -> String {
    // Deterministic fake ID for demo (no external crates needed)
    use std::time::{SystemTime, UNIX_EPOCH};
    let nanos = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .subsec_nanos();
    format!("{:08x}", nanos)
}

fn main() {
    // Build factories from configuration (in reality, read from env/config)
    let factories: Vec<Box<dyn PaymentGatewayFactory>> = vec![
        Box::new(StripeGatewayFactory  { api_key:   "sk_test_abcdef1234567890".into() }),
        Box::new(PayPalGatewayFactory  { client_id: "AYSq3RDG...".into() }),
        Box::new(CryptoGatewayFactory  { wallet: "0xd8dA6BF26964aF9D7eEd9e03E53415D37aA9604".into(), network: "ethereum".into() }),
    ];

    println!("=== Payment Gateway Factory Method Demo ===\n");

    for factory in &factories {
        factory.setup_and_describe();
    }

    println!("\n=== Processing payments ===");

    // Each factory creates its own processor — client doesn't know the type
    let stripe_proc  = factories[0].create_processor();
    let paypal_proc  = factories[1].create_processor();
    let crypto_proc  = factories[2].create_processor();

    process_order(stripe_proc.as_ref(),  99.99, "USD");
    process_order(paypal_proc.as_ref(),  49.00, "EUR");
    process_order(crypto_proc.as_ref(),  0.0015, "BTC");

    // Demonstrate validation error
    println!("\n--- Attempting unsupported currency ---");
    let p = factories[0].create_processor();
    match p.validate(10.0, "BTC") {
        Err(e) => println!("Stripe validation error: {}", e),
        Ok(_)  => println!("Unexpected success"),
    }
}
