package main

import (
	"fmt"
	"strings"
	"time"
)

// Adapter Pattern
// Scenario: Integrating a legacy payment processor into a modern checkout system
// Problem: The new checkout service expects a unified PaymentGateway interface.
// Existing code uses three different legacy SDKs with incompatible method signatures,
// data formats, and error types. Rewriting the legacy SDKs is not an option.
//
// Go approach: Wrap each legacy client in an adapter struct that satisfies the
// target interface. The adapter translates calls, data formats, and errors.
// Go's implicit interface satisfaction means no changes to the legacy code.

// ---------- Target interface (what new code expects) ----------

// ChargeRequest is the normalised charge input.
type ChargeRequest struct {
	Amount      int64  // in smallest currency unit (cents)
	Currency    string // ISO 4217 (USD, EUR, GBP)
	CardToken   string // tokenised card reference
	Description string
	Idempotency string // prevents duplicate charges
}

// ChargeResult is the normalised charge output.
type ChargeResult struct {
	TransactionID string
	Status        string // "succeeded" | "declined" | "error"
	ProcessedAt   time.Time
	Gateway       string
}

// PaymentGateway is the interface the new checkout service depends on.
// All legacy adapters must satisfy this — without modifying the legacy code.
type PaymentGateway interface {
	Charge(req ChargeRequest) (ChargeResult, error)
	Refund(transactionID string, amount int64) error
	Name() string
}

// ---------- Legacy systems (incompatible, cannot be modified) ----------

// legacyStripeSDK simulates the old Stripe client with a different API.
type legacyStripeSDK struct{ secretKey string }

func (s *legacyStripeSDK) CreateCharge(amountCents int, currency, token, desc string) (string, error) {
	fmt.Printf("  [LegacyStripe] CreateCharge(%d %s, token=%s)\n", amountCents, currency, token)
	return "ch_" + token[:4] + "_stripe", nil
}
func (s *legacyStripeSDK) VoidCharge(chargeID string, _ int) error {
	fmt.Printf("  [LegacyStripe] VoidCharge(%s)\n", chargeID)
	return nil
}

// legacyPayPalSDK simulates the old PayPal REST client.
type legacyPayPalSDK struct {
	clientID string
	secret   string
}

// PayPal uses dollars as floats (a classic pain point), not cents.
func (p *legacyPayPalSDK) ExecutePayment(dollarAmount float64, curr, ref, note string) (map[string]string, error) {
	fmt.Printf("  [LegacyPayPal] ExecutePayment($%.2f %s, ref=%s)\n", dollarAmount, curr, ref)
	return map[string]string{"id": "PAYID-" + strings.ToUpper(ref[:4]), "state": "approved"}, nil
}
func (p *legacyPayPalSDK) RefundPayment(paymentID string, dollars float64) error {
	fmt.Printf("  [LegacyPayPal] RefundPayment(%s, $%.2f)\n", paymentID, dollars)
	return nil
}

// legacyBraintreeSDK simulates an old Braintree client with XML-style responses.
type legacyBraintreeSDK struct{ merchantID string }

type braintreeResult struct {
	Success bool
	TxnID   string
	Message string
}

func (b *legacyBraintreeSDK) SubmitTransaction(nonce string, amountStr string) braintreeResult {
	fmt.Printf("  [LegacyBraintree] SubmitTransaction(nonce=%s, amount=%s)\n", nonce, amountStr)
	return braintreeResult{Success: true, TxnID: "bt_" + nonce[:6], Message: "approved"}
}
func (b *legacyBraintreeSDK) RefundTransaction(txnID, amountStr string) braintreeResult {
	return braintreeResult{Success: true, TxnID: txnID, Message: "refunded"}
}

// ---------- Adapters ----------

// StripeAdapter wraps legacyStripeSDK to satisfy PaymentGateway.
type StripeAdapter struct {
	sdk *legacyStripeSDK
}

func NewStripeGateway(secretKey string) PaymentGateway {
	return &StripeAdapter{sdk: &legacyStripeSDK{secretKey: secretKey}}
}

func (a *StripeAdapter) Charge(req ChargeRequest) (ChargeResult, error) {
	// Adapter translates: ChargeRequest -> legacy params
	txnID, err := a.sdk.CreateCharge(int(req.Amount), req.Currency, req.CardToken, req.Description)
	if err != nil {
		return ChargeResult{}, fmt.Errorf("stripe: %w", err)
	}
	return ChargeResult{
		TransactionID: txnID,
		Status:        "succeeded",
		ProcessedAt:   time.Now(),
		Gateway:       a.Name(),
	}, nil
}

func (a *StripeAdapter) Refund(txnID string, amount int64) error {
	return a.sdk.VoidCharge(txnID, int(amount))
}

func (a *StripeAdapter) Name() string { return "Stripe" }

// PayPalAdapter wraps legacyPayPalSDK.
type PayPalAdapter struct {
	sdk *legacyPayPalSDK
}

func NewPayPalGateway(clientID, secret string) PaymentGateway {
	return &PayPalAdapter{sdk: &legacyPayPalSDK{clientID: clientID, secret: secret}}
}

func (a *PayPalAdapter) Charge(req ChargeRequest) (ChargeResult, error) {
	// Key translation: cents (int64) -> dollars (float64)
	dollars := float64(req.Amount) / 100.0
	result, err := a.sdk.ExecutePayment(dollars, req.Currency, req.Idempotency, req.Description)
	if err != nil {
		return ChargeResult{}, fmt.Errorf("paypal: %w", err)
	}
	status := "succeeded"
	if result["state"] != "approved" {
		status = "declined"
	}
	return ChargeResult{
		TransactionID: result["id"],
		Status:        status,
		ProcessedAt:   time.Now(),
		Gateway:       a.Name(),
	}, nil
}

func (a *PayPalAdapter) Refund(txnID string, amount int64) error {
	return a.sdk.RefundPayment(txnID, float64(amount)/100.0)
}

func (a *PayPalAdapter) Name() string { return "PayPal" }

// BraintreeAdapter wraps legacyBraintreeSDK.
type BraintreeAdapter struct {
	sdk *legacyBraintreeSDK
}

func NewBraintreeGateway(merchantID string) PaymentGateway {
	return &BraintreeAdapter{sdk: &legacyBraintreeSDK{merchantID: merchantID}}
}

func (a *BraintreeAdapter) Charge(req ChargeRequest) (ChargeResult, error) {
	// Braintree expects a string like "12.99", not cents.
	amountStr := fmt.Sprintf("%.2f", float64(req.Amount)/100.0)
	res := a.sdk.SubmitTransaction(req.CardToken, amountStr)
	if !res.Success {
		return ChargeResult{}, fmt.Errorf("braintree: %s", res.Message)
	}
	return ChargeResult{
		TransactionID: res.TxnID,
		Status:        "succeeded",
		ProcessedAt:   time.Now(),
		Gateway:       a.Name(),
	}, nil
}

func (a *BraintreeAdapter) Refund(txnID string, amount int64) error {
	amountStr := fmt.Sprintf("%.2f", float64(amount)/100.0)
	res := a.sdk.RefundTransaction(txnID, amountStr)
	if !res.Success {
		return fmt.Errorf("braintree refund failed: %s", res.Message)
	}
	return nil
}

func (a *BraintreeAdapter) Name() string { return "Braintree" }

// ---------- Checkout service (depends only on PaymentGateway) ----------

// CheckoutService is the new code — it never references any legacy type.
type CheckoutService struct {
	gateway PaymentGateway
}

func NewCheckoutService(g PaymentGateway) *CheckoutService {
	return &CheckoutService{gateway: g}
}

func (s *CheckoutService) Purchase(cardToken string, amountCents int64, currency string) error {
	req := ChargeRequest{
		Amount:      amountCents,
		Currency:    currency,
		CardToken:   cardToken,
		Description: "Order #ORD-99812",
		Idempotency: "idem-" + cardToken[:6],
	}
	result, err := s.gateway.Charge(req)
	if err != nil {
		return fmt.Errorf("checkout failed via %s: %w", s.gateway.Name(), err)
	}
	fmt.Printf("  => %s charge %s: txn=%s at %s\n",
		result.Gateway, result.Status, result.TransactionID, result.ProcessedAt.Format("15:04:05"))
	return nil
}

func main() {
	req := ChargeRequest{
		Amount:    4999, // $49.99
		Currency:  "USD",
		CardToken: "tok_visa_4242",
	}

	gateways := []PaymentGateway{
		NewStripeGateway("sk_live_xxx"),
		NewPayPalGateway("client-id", "secret"),
		NewBraintreeGateway("merchant-abc"),
	}

	fmt.Println("=== Charging via all three gateways (same interface) ===")
	for _, gw := range gateways {
		fmt.Printf("\n[%s]\n", gw.Name())
		checkout := NewCheckoutService(gw)
		if err := checkout.Purchase(req.CardToken, req.Amount, req.Currency); err != nil {
			fmt.Println("  error:", err)
			continue
		}
		// Refund through the same adapted interface.
		if err := gw.Refund("txn-001", 1000); err != nil {
			fmt.Println("  refund error:", err)
		} else {
			fmt.Printf("  => %s refund of $10.00 processed\n", gw.Name())
		}
	}
}
