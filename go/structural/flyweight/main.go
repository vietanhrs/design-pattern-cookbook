package main

import (
	"fmt"
	"strings"
	"sync"
)

// Flyweight Pattern
// Scenario: Cloud monitoring dashboard rendering millions of metric data points
// Problem: A time-series dashboard might render 10 million data points per refresh.
// Each data point has a value (unique) but also rendering metadata — color, unit,
// chart type, decimals, thresholds — that is shared across all points of the same
// metric. Storing full metadata per point wastes gigabytes of memory.
//
// Go approach: Split state into intrinsic (shared, immutable) and extrinsic (unique).
// A FlyweightFactory caches intrinsic objects; callers pass extrinsic state at use time.
// sync.Map (or a mutex-protected map) makes the factory safe for concurrent access.

// ---------- Flyweight: intrinsic (shared) state ----------

// MetricStyle holds all rendering metadata for one metric type.
// This is the flyweight — shared across thousands of data points.
// It must be immutable once created to be safely shared.
type MetricStyle struct {
	MetricName  string
	Unit        string   // "ms", "MB", "%", "req/s"
	Color       string   // hex color for the chart line
	ChartType   string   // "line", "bar", "gauge"
	Decimals    int      // decimal places to display
	WarnAbove   float64  // value that triggers yellow alert
	CritAbove   float64  // value that triggers red alert
}

func (ms *MetricStyle) Render(timestamp int64, value float64) string {
	formatted := fmt.Sprintf("%.*f%s", ms.Decimals, value, ms.Unit)
	alert := ""
	switch {
	case value >= ms.CritAbove:
		alert = " [CRITICAL]"
	case value >= ms.WarnAbove:
		alert = " [WARNING]"
	}
	return fmt.Sprintf("t=%d | %-25s | %s | color=%s%s",
		timestamp, ms.MetricName, formatted, ms.Color, alert)
}

// ---------- Flyweight factory ----------

// MetricStyleFactory creates and caches MetricStyle instances.
// Every call with the same metricName returns the same pointer — zero duplication.
type MetricStyleFactory struct {
	cache sync.Map // map[string]*MetricStyle — concurrency-safe without explicit locking
}

var globalFactory = &MetricStyleFactory{}

// GetStyle returns the cached flyweight for metricName, or creates it using fn.
func (f *MetricStyleFactory) GetStyle(metricName string, fn func() *MetricStyle) *MetricStyle {
	// sync.Map.LoadOrStore is atomic — only one goroutine creates the flyweight.
	val, _ := f.cache.LoadOrStore(metricName, fn())
	return val.(*MetricStyle)
}

func (f *MetricStyleFactory) Count() int {
	count := 0
	f.cache.Range(func(_, _ interface{}) bool { count++; return true })
	return count
}

// ---------- Extrinsic (unique) state ----------

// DataPoint holds only the unique data — timestamp and value.
// The shared MetricStyle is looked up at render time, not stored here.
type DataPoint struct {
	MetricName string  // key to look up the flyweight
	Timestamp  int64
	Value      float64
}

// Render fetches the shared style and renders the point with its unique value.
// The flyweight's intrinsic state + this point's extrinsic state = full output.
func (dp DataPoint) Render() string {
	style := getRegisteredStyle(dp.MetricName)
	if style == nil {
		return fmt.Sprintf("t=%d | %s = %.4f (no style)", dp.Timestamp, dp.MetricName, dp.Value)
	}
	return style.Render(dp.Timestamp, dp.Value)
}

// ---------- Style registry (bootstraps the flyweight factory) ----------

// registerStyle pre-populates the factory with known metric styles.
func registerStyle(name, unit, color, chartType string, decimals int, warn, crit float64) {
	globalFactory.GetStyle(name, func() *MetricStyle {
		return &MetricStyle{
			MetricName: name, Unit: unit, Color: color,
			ChartType: chartType, Decimals: decimals,
			WarnAbove: warn, CritAbove: crit,
		}
	})
}

func getRegisteredStyle(name string) *MetricStyle {
	val, ok := globalFactory.cache.Load(name)
	if !ok {
		return nil
	}
	return val.(*MetricStyle)
}

// ---------- Memory analysis helper ----------

func estimateMemory(uniquePoints int) {
	const styleBytes = 200      // approximate MetricStyle size in bytes
	const pointBytes = 32       // DataPoint: string(16) + int64(8) + float64(8)
	const fullObjectBytes = 232 // DataPoint + full MetricStyle copy

	withFlyweight := uniquePoints*pointBytes + globalFactory.Count()*styleBytes
	withoutFlyweight := uniquePoints * fullObjectBytes

	fmt.Printf("\n--- Memory Analysis for %d data points ---\n", uniquePoints)
	fmt.Printf("  Without flyweight: ~%s\n", humanBytes(int64(withoutFlyweight)))
	fmt.Printf("  With flyweight:    ~%s\n", humanBytes(int64(withFlyweight)))
	fmt.Printf("  Saved: ~%s (%.1f%% reduction)\n",
		humanBytes(int64(withoutFlyweight-withFlyweight)),
		float64(withoutFlyweight-withFlyweight)/float64(withoutFlyweight)*100)
	fmt.Printf("  Flyweight objects in cache: %d (vs %d full copies)\n",
		globalFactory.Count(), uniquePoints)
}

func humanBytes(b int64) string {
	switch {
	case b >= 1<<30:
		return fmt.Sprintf("%.1f GB", float64(b)/float64(1<<30))
	case b >= 1<<20:
		return fmt.Sprintf("%.1f MB", float64(b)/float64(1<<20))
	case b >= 1<<10:
		return fmt.Sprintf("%.1f KB", float64(b)/float64(1<<10))
	default:
		return fmt.Sprintf("%d B", b)
	}
}

func main() {
	// Register metric styles once (these are the flyweights).
	registerStyle("cpu.usage",       "%",    "#FF6B6B", "gauge", 1, 70.0, 90.0)
	registerStyle("memory.used",     "MB",   "#4ECDC4", "line",  0, 6000, 7500)
	registerStyle("http.latency_p99","ms",   "#45B7D1", "line",  1, 200.0, 500.0)
	registerStyle("disk.io.read",    "MB/s", "#96CEB4", "bar",   2, 100.0, 200.0)
	registerStyle("error.rate",      "%",    "#FF4500", "line",  2, 1.0,   5.0)
	registerStyle("requests.per_sec","req/s","#DDA0DD", "line",  0, 5000, 10000)

	fmt.Printf("Flyweight objects created: %d metric styles\n\n", globalFactory.Count())

	// Simulate a burst of 12 data points across 6 metrics.
	// In production this would be millions of points — all sharing the same 6 style objects.
	dataPoints := []DataPoint{
		{"cpu.usage", 1711234800, 45.3},
		{"cpu.usage", 1711234860, 72.1},   // warning
		{"cpu.usage", 1711234920, 93.8},   // critical
		{"memory.used", 1711234800, 4096},
		{"memory.used", 1711234860, 6200}, // warning
		{"http.latency_p99", 1711234800, 85.4},
		{"http.latency_p99", 1711234860, 312.7}, // warning
		{"http.latency_p99", 1711234920, 621.0}, // critical
		{"error.rate", 1711234800, 0.12},
		{"error.rate", 1711234860, 3.8},   // warning
		{"error.rate", 1711234920, 7.2},   // critical
		{"requests.per_sec", 1711234800, 3200},
	}

	fmt.Println("=== Rendered Data Points ===")
	fmt.Println(strings.Repeat("-", 65))
	for _, dp := range dataPoints {
		fmt.Println(dp.Render())
	}

	// Verify shared identity — all cpu.usage points share one style object.
	style1 := getRegisteredStyle("cpu.usage")
	style2 := getRegisteredStyle("cpu.usage")
	fmt.Printf("\nSame style object pointer: %v (%p == %p)\n", style1 == style2, style1, style2)

	// Project memory savings at scale.
	estimateMemory(10_000_000) // 10 million data points
}
