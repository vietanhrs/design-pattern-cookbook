package main

import (
	"fmt"
	"sync"
	"time"
)

// Observer Pattern
// Scenario: Stock price feed with multiple downstream consumers
// Problem: A market data feed emits real-time price updates. Multiple subsystems
// — a trading engine, a risk monitor, an audit logger, and a UI dashboard — all
// need to react to price changes without the feed knowing anything about them.
// Adding or removing a consumer must not touch the feed's code.
//
// Go approach: Two implementations are shown side by side:
// 1. Classic interface-based Observer (synchronous, deterministic ordering).
// 2. Channel-based Observer (asynchronous, decoupled via goroutines) — the
//    idiomatic Go equivalent of reactive streams.
// Both use the same Subject (StockFeed) so you can compare trade-offs.

// ---------- Event ----------

type PriceEvent struct {
	Symbol    string
	Price     float64
	Change    float64 // delta from previous
	Timestamp time.Time
}

func (e PriceEvent) String() string {
	dir := "+"
	if e.Change < 0 {
		dir = ""
	}
	return fmt.Sprintf("%s $%.2f (%s%.2f) @ %s",
		e.Symbol, e.Price, dir, e.Change, e.Timestamp.Format("15:04:05.000"))
}

// ---------- Interface-based Observer ----------

// Observer receives synchronous notifications.
type Observer interface {
	OnPriceUpdate(e PriceEvent)
	Name() string
}

// Subject manages observer registration and notification.
type Subject interface {
	Subscribe(o Observer)
	Unsubscribe(o Observer)
	Notify(e PriceEvent)
}

// ---------- StockFeed (Concrete Subject) ----------

// StockFeed is the observable price source.
type StockFeed struct {
	mu        sync.RWMutex
	observers []Observer
	prices    map[string]float64
}

func NewStockFeed() *StockFeed {
	return &StockFeed{prices: make(map[string]float64)}
}

func (f *StockFeed) Subscribe(o Observer) {
	f.mu.Lock()
	defer f.mu.Unlock()
	f.observers = append(f.observers, o)
	fmt.Printf("  [feed] %q subscribed\n", o.Name())
}

func (f *StockFeed) Unsubscribe(o Observer) {
	f.mu.Lock()
	defer f.mu.Unlock()
	for i, obs := range f.observers {
		if obs.Name() == o.Name() {
			f.observers = append(f.observers[:i], f.observers[i+1:]...)
			fmt.Printf("  [feed] %q unsubscribed\n", o.Name())
			return
		}
	}
}

func (f *StockFeed) Notify(e PriceEvent) {
	f.mu.RLock()
	snapshot := make([]Observer, len(f.observers))
	copy(snapshot, f.observers)
	f.mu.RUnlock()

	for _, o := range snapshot {
		o.OnPriceUpdate(e)
	}
}

// UpdatePrice emits a new price and notifies all observers.
func (f *StockFeed) UpdatePrice(symbol string, price float64) {
	prev := f.prices[symbol]
	f.prices[symbol] = price
	e := PriceEvent{
		Symbol:    symbol,
		Price:     price,
		Change:    price - prev,
		Timestamp: time.Now(),
	}
	fmt.Printf("\n[feed] price update: %s\n", e)
	f.Notify(e)
}

// ---------- Concrete Observers ----------

// TradingEngine places buy/sell orders based on thresholds.
type TradingEngine struct {
	name       string
	buyBelow   map[string]float64
	sellAbove  map[string]float64
}

func NewTradingEngine(buyBelow, sellAbove map[string]float64) *TradingEngine {
	return &TradingEngine{name: "trading-engine", buyBelow: buyBelow, sellAbove: sellAbove}
}

func (t *TradingEngine) Name() string { return t.name }

func (t *TradingEngine) OnPriceUpdate(e PriceEvent) {
	if threshold, ok := t.sellAbove[e.Symbol]; ok && e.Price > threshold {
		fmt.Printf("  [%s] SELL %s at $%.2f (threshold: $%.2f)\n",
			t.name, e.Symbol, e.Price, threshold)
	} else if threshold, ok := t.buyBelow[e.Symbol]; ok && e.Price < threshold {
		fmt.Printf("  [%s] BUY  %s at $%.2f (threshold: $%.2f)\n",
			t.name, e.Symbol, e.Price, threshold)
	}
}

// RiskMonitor triggers alerts when price moves exceed a percentage.
type RiskMonitor struct {
	name      string
	threshold float64 // e.g. 0.05 = 5%
}

func NewRiskMonitor(alertThresholdPct float64) *RiskMonitor {
	return &RiskMonitor{name: "risk-monitor", threshold: alertThresholdPct}
}

func (r *RiskMonitor) Name() string { return r.name }

func (r *RiskMonitor) OnPriceUpdate(e PriceEvent) {
	if e.Price == 0 {
		return
	}
	pct := e.Change / (e.Price - e.Change)
	if pct < 0 {
		pct = -pct
	}
	if pct >= r.threshold {
		fmt.Printf("  [%s] ALERT %s moved %.1f%% (limit: %.1f%%)\n",
			r.name, e.Symbol, pct*100, r.threshold*100)
	}
}

// AuditLogger records every event to an in-memory log.
type AuditLogger struct {
	name string
	log  []string
}

func NewAuditLogger() *AuditLogger { return &AuditLogger{name: "audit-logger"} }
func (a *AuditLogger) Name() string { return a.name }

func (a *AuditLogger) OnPriceUpdate(e PriceEvent) {
	entry := fmt.Sprintf("PRICE %s", e)
	a.log = append(a.log, entry)
	fmt.Printf("  [%s] logged: %s\n", a.name, entry)
}

func (a *AuditLogger) PrintLog() {
	fmt.Printf("\n[%s] full log (%d entries):\n", a.name, len(a.log))
	for i, l := range a.log {
		fmt.Printf("  %d: %s\n", i+1, l)
	}
}

// ---------- Channel-based Observer (idiomatic Go) ----------

// AsyncObserver receives events on a buffered channel, processed by a goroutine.
type AsyncObserver struct {
	name string
	ch   chan PriceEvent
	done chan struct{}
}

func NewAsyncObserver(name string, bufSize int, handler func(PriceEvent)) *AsyncObserver {
	o := &AsyncObserver{
		name: name,
		ch:   make(chan PriceEvent, bufSize),
		done: make(chan struct{}),
	}
	go func() {
		defer close(o.done)
		for e := range o.ch {
			handler(e)
		}
	}()
	return o
}

func (o *AsyncObserver) Name() string { return o.name }

func (o *AsyncObserver) OnPriceUpdate(e PriceEvent) {
	select {
	case o.ch <- e:
	default:
		fmt.Printf("  [%s] WARNING: channel full, dropping event for %s\n", o.name, e.Symbol)
	}
}

// Close shuts down the goroutine and waits for it to finish.
func (o *AsyncObserver) Close() {
	close(o.ch)
	<-o.done
}

// ---------- main ----------

func main() {
	fmt.Println("=== Observer Pattern: Real-Time Stock Price Feed ===\n")

	feed := NewStockFeed()

	// Synchronous observers
	engine := NewTradingEngine(
		map[string]float64{"AAPL": 170.0, "GOOG": 140.0},
		map[string]float64{"AAPL": 185.0, "GOOG": 160.0},
	)
	risk := NewRiskMonitor(0.03) // alert on 3%+ moves
	audit := NewAuditLogger()

	feed.Subscribe(engine)
	feed.Subscribe(risk)
	feed.Subscribe(audit)

	// Async observer: dashboard that renders without blocking the feed
	dashboard := NewAsyncObserver("dashboard", 16, func(e PriceEvent) {
		fmt.Printf("  [dashboard] rendering chart: %s\n", e)
	})
	feed.Subscribe(dashboard)

	fmt.Println("\n--- Price updates ---")
	feed.UpdatePrice("AAPL", 175.00)
	feed.UpdatePrice("AAPL", 186.50) // triggers sell
	feed.UpdatePrice("GOOG", 155.00)
	feed.UpdatePrice("GOOG", 138.00) // triggers risk alert + buy

	// Give async observer time to process
	time.Sleep(10 * time.Millisecond)

	// Unsubscribe the trading engine mid-session
	fmt.Println("\n--- Unsubscribing trading engine ---")
	feed.Unsubscribe(engine)
	feed.UpdatePrice("AAPL", 168.00) // no trading signal now

	time.Sleep(10 * time.Millisecond)
	dashboard.Close()

	audit.PrintLog()
}
