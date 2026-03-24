package main

import (
	"fmt"
	"math"
	"sort"
	"strings"
)

// Strategy Pattern
// Scenario: E-commerce shipping cost calculator
// Problem: Shipping cost depends on carrier, package dimensions, destination,
// and promotional rules. The rules change per region, per season, and per
// business agreement. Hardcoding every pricing model in one class creates a
// combinatorial explosion. New carriers must not require touching existing code.
//
// Go approach: Strategy is idiomatic Go — it maps directly to a function type
// or a small interface. We show both:
// 1. Function-type strategy (ShippingFn) for simple stateless calculations.
// 2. Interface-type strategy (ShippingStrategy) for stateful strategies that
//    carry configuration (e.g., carrier API credentials, rate tables).
// The ShippingCalculator (context) holds a current strategy and delegates all
// cost computation to it.

// ---------- Domain types ----------

type Package struct {
	WeightKg    float64
	LengthCm    float64
	WidthCm     float64
	HeightCm    float64
	Destination string
}

// DimWeight returns dimensional weight in kg (industry standard formula).
func (p Package) DimWeight(divisor float64) float64 {
	return (p.LengthCm * p.WidthCm * p.HeightCm) / divisor
}

// BillableWeight returns the higher of actual and dimensional weight.
func (p Package) BillableWeight(divisor float64) float64 {
	return math.Max(p.WeightKg, p.DimWeight(divisor))
}

type ShippingQuote struct {
	Carrier     string
	ServiceName string
	Cost        float64
	EstDays     int
}

func (q ShippingQuote) String() string {
	return fmt.Sprintf("%-12s %-20s $%6.2f  %d day(s)", q.Carrier, q.ServiceName, q.Cost, q.EstDays)
}

// ---------- Function-type strategy (lightweight) ----------

// ShippingFn is a first-class function strategy. Suitable for stateless calculations
// that don't need to carry configuration.
type ShippingFn func(pkg Package) ShippingQuote

// ---------- Interface strategy (for configurable carriers) ----------

// ShippingStrategy is the strategy interface. Use this when a strategy needs
// to hold configuration (rate tables, credentials, regional rules).
type ShippingStrategy interface {
	Calculate(pkg Package) ShippingQuote
	Name() string
}

// ---------- Concrete Strategies ----------

// FlatRateStrategy: fixed price regardless of package attributes.
type FlatRateStrategy struct {
	carrier string
	cost    float64
	days    int
}

func NewFlatRate(carrier string, cost float64, days int) *FlatRateStrategy {
	return &FlatRateStrategy{carrier: carrier, cost: cost, days: days}
}

func (s *FlatRateStrategy) Name() string { return s.carrier + "-flat" }

func (s *FlatRateStrategy) Calculate(pkg Package) ShippingQuote {
	return ShippingQuote{Carrier: s.carrier, ServiceName: "Flat Rate", Cost: s.cost, EstDays: s.days}
}

// WeightBasedStrategy: price scales with billable weight.
type WeightBasedStrategy struct {
	carrier     string
	ratePerKg   float64
	minCharge   float64
	dimDivisor  float64
	days        int
}

func NewWeightBased(carrier string, ratePerKg, minCharge, dimDivisor float64, days int) *WeightBasedStrategy {
	return &WeightBasedStrategy{
		carrier: carrier, ratePerKg: ratePerKg, minCharge: minCharge,
		dimDivisor: dimDivisor, days: days,
	}
}

func (s *WeightBasedStrategy) Name() string { return s.carrier + "-weight" }

func (s *WeightBasedStrategy) Calculate(pkg Package) ShippingQuote {
	billable := pkg.BillableWeight(s.dimDivisor)
	cost := math.Max(s.minCharge, billable*s.ratePerKg)
	return ShippingQuote{
		Carrier:     s.carrier,
		ServiceName: fmt.Sprintf("Weight-Based (%.1fkg billable)", billable),
		Cost:        math.Round(cost*100) / 100,
		EstDays:     s.days,
	}
}

// ZoneBasedStrategy: price depends on destination zone.
type ZoneBasedStrategy struct {
	carrier    string
	zoneRates  map[string]float64 // zone prefix -> rate per kg
	dimDivisor float64
	zoneDays   map[string]int
}

func NewZoneBased(carrier string, zoneRates map[string]float64, zoneDays map[string]int, dimDivisor float64) *ZoneBasedStrategy {
	return &ZoneBasedStrategy{
		carrier: carrier, zoneRates: zoneRates, zoneDays: zoneDays, dimDivisor: dimDivisor,
	}
}

func (s *ZoneBasedStrategy) Name() string { return s.carrier + "-zone" }

func (s *ZoneBasedStrategy) Calculate(pkg Package) ShippingQuote {
	rate := 15.0 // default rate
	days := 7
	for prefix, r := range s.zoneRates {
		if strings.HasPrefix(pkg.Destination, prefix) {
			rate = r
			days = s.zoneDays[prefix]
			break
		}
	}
	billable := pkg.BillableWeight(s.dimDivisor)
	cost := math.Round(billable*rate*100) / 100
	return ShippingQuote{
		Carrier:     s.carrier,
		ServiceName: fmt.Sprintf("Zone (%s)", pkg.Destination),
		Cost:        cost,
		EstDays:     days,
	}
}

// DiscountedStrategy wraps another strategy and applies a percentage discount.
// This is the Strategy + Decorator combo — a common Go composition pattern.
type DiscountedStrategy struct {
	inner       ShippingStrategy
	discountPct float64
	reason      string
}

func WithDiscount(s ShippingStrategy, pct float64, reason string) *DiscountedStrategy {
	return &DiscountedStrategy{inner: s, discountPct: pct, reason: reason}
}

func (d *DiscountedStrategy) Name() string { return d.inner.Name() + "-discounted" }

func (d *DiscountedStrategy) Calculate(pkg Package) ShippingQuote {
	q := d.inner.Calculate(pkg)
	q.Cost = math.Round(q.Cost*(1-d.discountPct)*100) / 100
	q.ServiceName += fmt.Sprintf(" [-%d%% %s]", int(d.discountPct*100), d.reason)
	return q
}

// ---------- ShippingCalculator (Context) ----------

// ShippingCalculator holds the active strategy. Callers swap strategies at runtime.
type ShippingCalculator struct {
	strategy ShippingStrategy
}

func NewShippingCalculator(s ShippingStrategy) *ShippingCalculator {
	return &ShippingCalculator{strategy: s}
}

func (c *ShippingCalculator) SetStrategy(s ShippingStrategy) {
	fmt.Printf("  [calc] strategy changed: %s -> %s\n", c.strategy.Name(), s.Name())
	c.strategy = s
}

func (c *ShippingCalculator) Quote(pkg Package) ShippingQuote {
	return c.strategy.Calculate(pkg)
}

// ---------- Rate shopping: compare all strategies ----------

// BestQuote returns the cheapest quote across all provided strategies.
func BestQuote(pkg Package, strategies []ShippingStrategy) ShippingQuote {
	var best ShippingQuote
	for i, s := range strategies {
		q := s.Calculate(pkg)
		if i == 0 || q.Cost < best.Cost {
			best = q
		}
	}
	return best
}

// AllQuotes returns quotes from all strategies, sorted by cost.
func AllQuotes(pkg Package, strategies []ShippingStrategy) []ShippingQuote {
	quotes := make([]ShippingQuote, len(strategies))
	for i, s := range strategies {
		quotes[i] = s.Calculate(pkg)
	}
	sort.Slice(quotes, func(i, j int) bool { return quotes[i].Cost < quotes[j].Cost })
	return quotes
}

// ---------- main ----------

func main() {
	fmt.Println("=== Strategy Pattern: Shipping Cost Calculator ===\n")

	// Define available carriers as strategies.
	usps := NewFlatRate("USPS", 8.95, 5)
	fedex := NewWeightBased("FedEx", 2.50, 12.00, 5000, 2)
	ups := NewZoneBased("UPS",
		map[string]float64{"US-": 3.20, "CA-": 6.00, "EU-": 9.50},
		map[string]int{"US-": 3, "CA-": 5, "EU-": 10},
		4000,
	)
	dhl := NewWeightBased("DHL", 4.00, 15.00, 4000, 1)

	// Promotional discount on DHL for the holiday season.
	dhlHoliday := WithDiscount(dhl, 0.15, "holiday")

	allStrategies := []ShippingStrategy{usps, fedex, ups, dhlHoliday}

	// Package 1: small, light domestic parcel
	pkg1 := Package{WeightKg: 0.5, LengthCm: 20, WidthCm: 15, HeightCm: 10, Destination: "US-CA"}
	fmt.Printf("--- Package 1: %.1fkg, 20x15x10cm, %s ---\n", pkg1.WeightKg, pkg1.Destination)
	for _, q := range AllQuotes(pkg1, allStrategies) {
		fmt.Printf("  %s\n", q)
	}
	fmt.Printf("  >> Best: %s\n", BestQuote(pkg1, allStrategies))

	// Package 2: bulky but light (high dim-weight)
	pkg2 := Package{WeightKg: 1.0, LengthCm: 60, WidthCm: 50, HeightCm: 40, Destination: "EU-DE"}
	fmt.Printf("\n--- Package 2: %.1fkg, 60x50x40cm, %s ---\n", pkg2.WeightKg, pkg2.Destination)
	for _, q := range AllQuotes(pkg2, allStrategies) {
		fmt.Printf("  %s\n", q)
	}
	fmt.Printf("  >> Best: %s\n", BestQuote(pkg2, allStrategies))

	// Context switching strategies at runtime
	fmt.Println("\n--- Runtime strategy switching ---")
	calc := NewShippingCalculator(usps)
	fmt.Printf("  Quote (USPS flat): %s\n", calc.Quote(pkg1))

	calc.SetStrategy(fedex)
	fmt.Printf("  Quote (FedEx weight): %s\n", calc.Quote(pkg1))

	calc.SetStrategy(dhlHoliday)
	fmt.Printf("  Quote (DHL holiday): %s\n", calc.Quote(pkg1))

	// Function-type strategy for a one-off custom rule
	fmt.Println("\n--- Function-type strategy (custom: free shipping over $50 order) ---")
	type funcStrategy struct {
		name string
		fn   ShippingFn
	}
	freeShipping := func(pkg Package) ShippingQuote {
		_ = pkg // imagine we check the order total here
		return ShippingQuote{Carrier: "Custom", ServiceName: "Free Shipping (promo)", Cost: 0.00, EstDays: 7}
	}
	q := freeShipping(pkg1)
	fmt.Printf("  %s\n", q)
}
