// Adapter Pattern — Legacy Payment Gateway Integration
//
// Problem: The application has a modern PaymentService interface, but must
// integrate a legacy bank SDK that exposes an incompatible API. We can't
// modify the legacy library. The Adapter translates between the two.
//
// Rust angle: We implement the modern trait on a wrapper struct that holds
// an owned (or borrowed) instance of the legacy type. Rust's "newtype" pattern
// is the natural home for the Adapter — we wrap without inheritance.

// ── Modern interface (what our application expects) ─────────────────────────

#[derive(Debug, Clone)]
pub struct PaymentRequest {
    pub amount_cents: u64,  // Modern API uses cents to avoid float math
    pub currency: String,
    pub recipient_account: String,
    pub reference: String,
    pub idempotency_key: String,
}

#[derive(Debug)]
pub struct PaymentResponse {
    pub success: bool,
    pub transaction_ref: String,
    pub fee_cents: u64,
    pub message: String,
}

pub trait PaymentService {
    fn send_payment(&self, req: &PaymentRequest) -> Result<PaymentResponse, String>;
    fn check_status(&self, transaction_ref: &str) -> Result<String, String>;
    fn cancel_payment(&self, transaction_ref: &str) -> Result<(), String>;
}

// ── Legacy bank SDK (third-party, unmodifiable) ──────────────────────────────
// This simulates the old API shape: floats, different naming, different error model.

pub struct LegacyBankSdk {
    endpoint: String,
    api_token: String,
}

impl LegacyBankSdk {
    pub fn new(endpoint: &str, api_token: &str) -> Self {
        LegacyBankSdk {
            endpoint: endpoint.to_string(),
            api_token: api_token.to_string(),
        }
    }

    // Legacy method: uses float amounts, different field names
    pub fn do_transfer(
        &self,
        amount: f64,
        currency_code: &str,
        dest_acct: &str,
        memo: &str,
    ) -> Result<(String, f64), i32> {
        println!(
            "[LegacySDK] POST {}/transfer amount={} currency={} dest={} memo={}",
            self.endpoint, amount, currency_code, dest_acct, memo
        );
        println!("[LegacySDK] Auth: Bearer {}...", &self.api_token[..6]);

        // Simulate success; legacy SDK returns (txn_id, fee_amount) or error code
        Ok((format!("LEGACY-TXN-{}", &memo[..8.min(memo.len())]), amount * 0.005))
    }

    pub fn query_txn(&self, txn_id: &str) -> Result<String, i32> {
        println!("[LegacySDK] GET {}/txn/{}", self.endpoint, txn_id);
        if txn_id.starts_with("LEGACY-TXN-") {
            Ok("COMPLETED".to_string())
        } else {
            Err(404)
        }
    }

    pub fn void_txn(&self, txn_id: &str) -> Result<(), i32> {
        println!("[LegacySDK] DELETE {}/txn/{}", self.endpoint, txn_id);
        if txn_id.starts_with("LEGACY-TXN-") { Ok(()) } else { Err(404) }
    }
}

// ── Adapter ──────────────────────────────────────────────────────────────────
// LegacyBankAdapter owns the LegacyBankSdk and implements the modern PaymentService.
// It translates: cents → float, error codes → Strings, field names, etc.

pub struct LegacyBankAdapter {
    sdk: LegacyBankSdk,  // Owns the legacy SDK instance
}

impl LegacyBankAdapter {
    pub fn new(sdk: LegacyBankSdk) -> Self {
        LegacyBankAdapter { sdk }
    }

    fn translate_error_code(code: i32) -> String {
        match code {
            400 => "Bad request to legacy SDK".to_string(),
            401 => "Legacy SDK authentication failed".to_string(),
            404 => "Transaction not found in legacy system".to_string(),
            429 => "Legacy SDK rate limit exceeded".to_string(),
            _   => format!("Legacy SDK error code: {}", code),
        }
    }
}

impl PaymentService for LegacyBankAdapter {
    fn send_payment(&self, req: &PaymentRequest) -> Result<PaymentResponse, String> {
        // Translate: cents → float dollars
        let amount_float = req.amount_cents as f64 / 100.0;

        // The legacy SDK doesn't have idempotency keys; embed in memo
        let memo = format!("{}|{}", req.reference, req.idempotency_key);

        self.sdk
            .do_transfer(amount_float, &req.currency, &req.recipient_account, &memo)
            .map(|(txn_id, fee_float)| PaymentResponse {
                success: true,
                transaction_ref: txn_id,
                fee_cents: (fee_float * 100.0).round() as u64,  // float → cents
                message: "Transfer completed via legacy gateway".to_string(),
            })
            .map_err(Self::translate_error_code)
    }

    fn check_status(&self, transaction_ref: &str) -> Result<String, String> {
        self.sdk
            .query_txn(transaction_ref)
            .map_err(Self::translate_error_code)
    }

    fn cancel_payment(&self, transaction_ref: &str) -> Result<(), String> {
        self.sdk
            .void_txn(transaction_ref)
            .map_err(Self::translate_error_code)
    }
}

// ── Another Adapter: Stripe-style API ────────────────────────────────────────

pub struct ModernStripeClient {
    secret_key: String,
}

impl ModernStripeClient {
    pub fn new(secret_key: &str) -> Self {
        ModernStripeClient { secret_key: secret_key.to_string() }
    }
}

impl PaymentService for ModernStripeClient {
    fn send_payment(&self, req: &PaymentRequest) -> Result<PaymentResponse, String> {
        println!(
            "[Stripe] POST /v1/payment_intents amount={} currency={} idempotency_key={}",
            req.amount_cents, req.currency, req.idempotency_key
        );
        Ok(PaymentResponse {
            success: true,
            transaction_ref: format!("pi_stripe_{}", req.idempotency_key),
            fee_cents: (req.amount_cents as f64 * 0.029 + 30.0) as u64,
            message: "Stripe payment intent confirmed".to_string(),
        })
    }

    fn check_status(&self, transaction_ref: &str) -> Result<String, String> {
        println!("[Stripe] GET /v1/payment_intents/{}", transaction_ref);
        Ok("succeeded".to_string())
    }

    fn cancel_payment(&self, transaction_ref: &str) -> Result<(), String> {
        println!("[Stripe] POST /v1/payment_intents/{}/cancel", transaction_ref);
        Ok(())
    }
}

// ── Client code ──────────────────────────────────────────────────────────────
// Operates entirely against the PaymentService trait — never knows whether
// it's talking to the legacy adapter or the modern client.

fn process_payout(service: &dyn PaymentService, amount_cents: u64, recipient: &str) {
    let req = PaymentRequest {
        amount_cents,
        currency: "USD".to_string(),
        recipient_account: recipient.to_string(),
        reference: "PAYOUT-2024-099".to_string(),
        idempotency_key: "idem-key-abc123".to_string(),
    };

    println!("\nProcessing payout of ${:.2} to {}", amount_cents as f64 / 100.0, recipient);
    match service.send_payment(&req) {
        Ok(resp) => {
            println!("  Success! Txn: {} | Fee: ${:.2}", resp.transaction_ref, resp.fee_cents as f64 / 100.0);
            // Check status
            let status = service.check_status(&resp.transaction_ref).unwrap_or_default();
            println!("  Status: {}", status);
        }
        Err(e) => println!("  Failed: {}", e),
    }
}

fn main() {
    println!("=== Adapter Pattern: Legacy Payment Gateway ===\n");

    // Legacy bank adapter: wraps incompatible SDK behind modern interface
    let legacy_sdk = LegacyBankSdk::new("https://bank.legacy.internal/api/v1", "tok_secret");
    let adapter: Box<dyn PaymentService> = Box::new(LegacyBankAdapter::new(legacy_sdk));

    // Modern Stripe client: directly implements the interface
    let stripe: Box<dyn PaymentService> = Box::new(ModernStripeClient::new("sk_live_xxx"));

    // Same client code, different backends
    process_payout(adapter.as_ref(), 15000, "ACC-987654321");
    process_payout(stripe.as_ref(),  7599,  "ACC-123456789");

    println!("\n--- Testing cancellation via adapter ---");
    let sdk2 = LegacyBankSdk::new("https://bank.legacy.internal/api/v1", "tok_secret");
    let adapter2 = LegacyBankAdapter::new(sdk2);
    match adapter2.cancel_payment("LEGACY-TXN-PAYOUT-2") {
        Ok(())  => println!("Cancelled successfully"),
        Err(e)  => println!("Cancel failed: {}", e),
    }
}
