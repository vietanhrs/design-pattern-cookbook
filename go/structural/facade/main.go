package main

import (
	"fmt"
	"strings"
	"time"
)

// Facade Pattern
// Scenario: E-commerce order placement
// Problem: Placing an order involves many subsystems: inventory reservation,
// payment processing, shipping calculation, fraud detection, email notifications,
// and audit logging. Calling all these directly from controller code creates
// tight coupling and makes the coordination logic hard to test or reuse.
//
// Go approach: Create an OrderFacade struct that owns (or depends on) each
// subsystem and exposes a single PlaceOrder() method. Clients get simplicity;
// the facade gets cohesion. Subsystems remain independently testable via interfaces.

// ---------- Subsystems ----------

// InventoryService manages product stock levels.
type InventoryService struct{}

func (s *InventoryService) Reserve(productID string, qty int) (string, error) {
	fmt.Printf("  [Inventory] Reserving %d x %s... ", qty, productID)
	if productID == "OUT-OF-STOCK" {
		fmt.Println("FAILED (out of stock)")
		return "", fmt.Errorf("product %s is out of stock", productID)
	}
	reservationID := fmt.Sprintf("RES-%s-%d", productID, time.Now().UnixNano()%100000)
	fmt.Printf("OK (reservation: %s)\n", reservationID)
	return reservationID, nil
}

func (s *InventoryService) Release(reservationID string) {
	fmt.Printf("  [Inventory] Released reservation %s\n", reservationID)
}

// FraudDetectionService scores an order for fraud risk.
type FraudDetectionService struct{}

type FraudScore struct {
	Score    float64 // 0.0 (safe) to 1.0 (fraud)
	Decision string  // "allow" | "review" | "block"
	Reasons  []string
}

func (s *FraudDetectionService) Evaluate(userID, cardToken string, amountCents int64) FraudScore {
	fmt.Printf("  [Fraud] Evaluating order for user %s... ", userID)
	// Simulate simple rule-based scoring.
	score := 0.1
	reasons := []string{}
	if amountCents > 100_000 {
		score += 0.3
		reasons = append(reasons, "high value order")
	}
	if strings.HasPrefix(cardToken, "suspicious") {
		score += 0.6
		reasons = append(reasons, "flagged card token")
	}
	decision := "allow"
	if score > 0.7 {
		decision = "block"
	} else if score > 0.4 {
		decision = "review"
	}
	fmt.Printf("score=%.2f, decision=%s\n", score, decision)
	return FraudScore{Score: score, Decision: decision, Reasons: reasons}
}

// PaymentService processes payments.
type PaymentService struct{}

type PaymentResult struct {
	TransactionID string
	Status        string
	AmountCents   int64
}

func (s *PaymentService) Charge(cardToken string, amountCents int64, currency string) (*PaymentResult, error) {
	fmt.Printf("  [Payment] Charging %s %d cents on card %s... ", currency, amountCents, cardToken[:8])
	if cardToken == "tok_declined" {
		fmt.Println("DECLINED")
		return nil, fmt.Errorf("card declined by issuer")
	}
	txnID := fmt.Sprintf("TXN-%d", time.Now().UnixNano()%1000000)
	fmt.Printf("OK (txn: %s)\n", txnID)
	return &PaymentResult{TransactionID: txnID, Status: "succeeded", AmountCents: amountCents}, nil
}

func (s *PaymentService) Refund(txnID string, amountCents int64) error {
	fmt.Printf("  [Payment] Refunding %d cents from txn %s\n", amountCents, txnID)
	return nil
}

// ShippingService calculates shipping and creates shipments.
type ShippingService struct{}

type ShipmentQuote struct {
	Carrier      string
	Method       string
	EstimatedDays int
	CostCents    int64
}

type Shipment struct {
	TrackingNumber string
	Carrier        string
	EstimatedDays  int
}

func (s *ShippingService) GetQuote(address, productID string, qty int) ShipmentQuote {
	fmt.Printf("  [Shipping] Getting quote for %d x %s to %s\n", qty, productID, address)
	return ShipmentQuote{Carrier: "FedEx", Method: "Ground", EstimatedDays: 5, CostCents: 799}
}

func (s *ShippingService) CreateShipment(reservationID, address string) Shipment {
	tracking := fmt.Sprintf("FX%d", time.Now().UnixNano()%1000000000)
	fmt.Printf("  [Shipping] Created shipment %s -> %s\n", tracking, address)
	return Shipment{TrackingNumber: tracking, Carrier: "FedEx", EstimatedDays: 5}
}

// NotificationService sends transactional emails/SMS.
type NotificationService struct{}

func (s *NotificationService) SendOrderConfirmation(email, orderID, trackingNum string) {
	fmt.Printf("  [Email] Sent order confirmation %s to %s (tracking: %s)\n",
		orderID, email, trackingNum)
}

func (s *NotificationService) SendOrderFailure(email, reason string) {
	fmt.Printf("  [Email] Sent failure notification to %s: %s\n", email, reason)
}

// AuditLogger records business events for compliance.
type AuditLogger struct{}

func (l *AuditLogger) Log(event, userID, detail string) {
	fmt.Printf("  [Audit] %s | user=%s | %s\n", event, userID, detail)
}

// ---------- Facade ----------

// OrderRequest is the unified input for the facade.
type OrderRequest struct {
	UserID    string
	Email     string
	ProductID string
	Quantity  int
	CardToken string
	Currency  string
	Address   string
}

// OrderResult is the unified output — clients don't see subsystem types.
type OrderResult struct {
	OrderID        string
	TransactionID  string
	TrackingNumber string
	TotalCents     int64
	EstimatedDays  int
}

// OrderFacade orchestrates all subsystems behind a single, simple method.
// This is the entire value of the pattern: complex coordination hidden behind
// a clean interface that reads like business language.
type OrderFacade struct {
	inventory *InventoryService
	fraud     *FraudDetectionService
	payment   *PaymentService
	shipping  *ShippingService
	notify    *NotificationService
	audit     *AuditLogger
}

func NewOrderFacade() *OrderFacade {
	return &OrderFacade{
		inventory: &InventoryService{},
		fraud:     &FraudDetectionService{},
		payment:   &PaymentService{},
		shipping:  &ShippingService{},
		notify:    &NotificationService{},
		audit:     &AuditLogger{},
	}
}

// PlaceOrder is the single, cohesive entry point clients call.
// It handles the full saga: check fraud → reserve inventory → charge →
// create shipment → notify → audit. On failure, it compensates.
func (f *OrderFacade) PlaceOrder(req OrderRequest) (*OrderResult, error) {
	orderID := fmt.Sprintf("ORD-%d", time.Now().UnixNano()%1000000)
	fmt.Printf("\n=== Placing order %s ===\n", orderID)
	f.audit.Log("ORDER_INITIATED", req.UserID, fmt.Sprintf("product=%s qty=%d", req.ProductID, req.Quantity))

	// Step 1: Fraud check — fail fast before any money moves.
	quote := f.shipping.GetQuote(req.Address, req.ProductID, req.Quantity)
	productCents := int64(2999 * req.Quantity) // simulated price lookup
	totalCents := productCents + quote.CostCents

	fraud := f.fraud.Evaluate(req.UserID, req.CardToken, totalCents)
	if fraud.Decision == "block" {
		reason := fmt.Sprintf("fraud score %.2f: %s", fraud.Score, strings.Join(fraud.Reasons, ", "))
		f.notify.SendOrderFailure(req.Email, "order blocked by fraud detection")
		f.audit.Log("ORDER_BLOCKED", req.UserID, reason)
		return nil, fmt.Errorf("order blocked: %s", reason)
	}

	// Step 2: Reserve inventory.
	reservationID, err := f.inventory.Reserve(req.ProductID, req.Quantity)
	if err != nil {
		f.notify.SendOrderFailure(req.Email, err.Error())
		f.audit.Log("ORDER_FAILED", req.UserID, "inventory: "+err.Error())
		return nil, fmt.Errorf("inventory reservation failed: %w", err)
	}

	// Step 3: Charge the card. On failure, release the reservation (compensate).
	payment, err := f.payment.Charge(req.CardToken, totalCents, req.Currency)
	if err != nil {
		f.inventory.Release(reservationID) // compensating transaction
		f.notify.SendOrderFailure(req.Email, "payment failed: "+err.Error())
		f.audit.Log("ORDER_FAILED", req.UserID, "payment: "+err.Error())
		return nil, fmt.Errorf("payment failed: %w", err)
	}

	// Step 4: Create shipment and notify customer.
	shipment := f.shipping.CreateShipment(reservationID, req.Address)
	f.notify.SendOrderConfirmation(req.Email, orderID, shipment.TrackingNumber)
	f.audit.Log("ORDER_PLACED", req.UserID,
		fmt.Sprintf("order=%s txn=%s tracking=%s total=%d",
			orderID, payment.TransactionID, shipment.TrackingNumber, totalCents))

	return &OrderResult{
		OrderID:        orderID,
		TransactionID:  payment.TransactionID,
		TrackingNumber: shipment.TrackingNumber,
		TotalCents:     totalCents,
		EstimatedDays:  shipment.EstimatedDays,
	}, nil
}

func main() {
	facade := NewOrderFacade()

	// Scenario 1: Successful order
	result, err := facade.PlaceOrder(OrderRequest{
		UserID:    "usr-42",
		Email:     "alice@example.com",
		ProductID: "GADGET-X",
		Quantity:  2,
		CardToken: "tok_visa_4242424242",
		Currency:  "USD",
		Address:   "123 Main St, San Francisco, CA 94105",
	})
	if err != nil {
		fmt.Println("Order failed:", err)
	} else {
		fmt.Printf("\nOrder placed! ID=%s, Tracking=%s, Total=$%.2f, ETA=%d days\n",
			result.OrderID, result.TrackingNumber,
			float64(result.TotalCents)/100.0, result.EstimatedDays)
	}

	// Scenario 2: Out-of-stock product
	_, err = facade.PlaceOrder(OrderRequest{
		UserID:    "usr-43",
		Email:     "bob@example.com",
		ProductID: "OUT-OF-STOCK",
		Quantity:  1,
		CardToken: "tok_visa_4242424242",
		Currency:  "USD",
		Address:   "456 Oak Ave, Austin, TX 78701",
	})
	fmt.Println("\nOut-of-stock error:", err)

	// Scenario 3: Declined card
	_, err = facade.PlaceOrder(OrderRequest{
		UserID:    "usr-44",
		Email:     "carol@example.com",
		ProductID: "GADGET-Y",
		Quantity:  1,
		CardToken: "tok_declined",
		Currency:  "USD",
		Address:   "789 Pine Rd, Seattle, WA 98101",
	})
	fmt.Println("\nDeclined card error:", err)
}
