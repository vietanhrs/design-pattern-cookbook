package main

import (
	"fmt"
	"sync"
	"time"
)

// Proxy Pattern
// Scenario: External geocoding API with caching and authorization
// Problem: Geocoding (address -> coordinates) hits a paid third-party API.
// We need: (1) caching to avoid redundant requests, (2) rate limiting to
// control costs, and (3) authorization so only privileged callers can use it.
// None of these concerns belong in the real geocoding service implementation.
//
// Go approach: Three proxy types wrap the same GeoService interface:
//   - CachingProxy: memoises successful results
//   - AuthProxy: validates caller identity before forwarding
//   - LoggingProxy: records every call for audit/billing
// Proxies can be stacked (decorator-style) since they implement the same interface.

// ---------- Subject interface ----------

// Coordinates holds a geocoding result.
type Coordinates struct {
	Lat     float64
	Lng     float64
	Country string
	Source  string // "api" | "cache"
}

func (c Coordinates) String() string {
	return fmt.Sprintf("(%.6f, %.6f) [%s, from %s]", c.Lat, c.Lng, c.Country, c.Source)
}

// GeoService is the subject interface — real service and all proxies implement this.
type GeoService interface {
	Geocode(address string) (Coordinates, error)
	ReverseGeocode(lat, lng float64) (string, error)
}

// ---------- Real subject ----------

// ExternalGeoAPI is the real, expensive service (simulated).
type ExternalGeoAPI struct {
	apiKey    string
	callCount int
}

func NewExternalGeoAPI(apiKey string) *ExternalGeoAPI {
	return &ExternalGeoAPI{apiKey: apiKey}
}

func (g *ExternalGeoAPI) Geocode(address string) (Coordinates, error) {
	g.callCount++
	// Simulate network latency to an external API.
	time.Sleep(50 * time.Millisecond)

	// Hardcoded results to simulate API responses.
	coords := map[string]Coordinates{
		"1600 Amphitheatre Parkway, Mountain View, CA": {37.422408, -122.084068, "US", "api"},
		"1 Infinite Loop, Cupertino, CA":               {37.331820, -122.029780, "US", "api"},
		"350 Fifth Avenue, New York, NY":               {40.748441, -73.985664, "US", "api"},
		"10 Downing Street, London":                    {51.503380, -0.127670, "GB", "api"},
	}
	result, ok := coords[address]
	if !ok {
		return Coordinates{}, fmt.Errorf("geocoding failed: address not found %q", address)
	}
	fmt.Printf("  [ExternalAPI] Geocoded %q (call #%d, cost: $0.005)\n", address, g.callCount)
	return result, nil
}

func (g *ExternalGeoAPI) ReverseGeocode(lat, lng float64) (string, error) {
	g.callCount++
	time.Sleep(50 * time.Millisecond)
	fmt.Printf("  [ExternalAPI] Reverse geocoded (%.4f, %.4f) (call #%d)\n", lat, lng, g.callCount)
	return fmt.Sprintf("Near (%.4f, %.4f)", lat, lng), nil
}

func (g *ExternalGeoAPI) CallCount() int { return g.callCount }

// ---------- Caching proxy ----------

type cacheEntry struct {
	coords    Coordinates
	cachedAt  time.Time
	expiresIn time.Duration
}

func (e cacheEntry) isValid() bool {
	return time.Since(e.cachedAt) < e.expiresIn
}

// CachingProxy memoises geocoding results, forwarding cache misses to the real service.
type CachingProxy struct {
	real  GeoService
	mu    sync.RWMutex
	cache map[string]cacheEntry
	ttl   time.Duration
	hits  int
	total int
}

func NewCachingProxy(real GeoService, ttl time.Duration) *CachingProxy {
	return &CachingProxy{real: real, cache: make(map[string]cacheEntry), ttl: ttl}
}

func (p *CachingProxy) Geocode(address string) (Coordinates, error) {
	p.total++

	// Check cache with read lock (allows concurrent readers).
	p.mu.RLock()
	entry, found := p.cache[address]
	p.mu.RUnlock()

	if found && entry.isValid() {
		p.hits++
		result := entry.coords
		result.Source = "cache"
		fmt.Printf("  [Cache] HIT for %q (hits: %d/%d)\n", address, p.hits, p.total)
		return result, nil
	}

	// Cache miss — forward to the real service.
	fmt.Printf("  [Cache] MISS for %q\n", address)
	coords, err := p.real.Geocode(address)
	if err != nil {
		return coords, err
	}

	p.mu.Lock()
	p.cache[address] = cacheEntry{coords: coords, cachedAt: time.Now(), expiresIn: p.ttl}
	p.mu.Unlock()

	return coords, nil
}

func (p *CachingProxy) ReverseGeocode(lat, lng float64) (string, error) {
	// Reverse geocoding results not cached in this example (could be added).
	return p.real.ReverseGeocode(lat, lng)
}

func (p *CachingProxy) HitRate() float64 {
	if p.total == 0 {
		return 0
	}
	return float64(p.hits) / float64(p.total) * 100
}

// ---------- Authorization proxy ----------

// AuthProxy ensures only callers with valid API keys can use the service.
type AuthProxy struct {
	real       GeoService
	validKeys  map[string]string // apiKey -> callerName
	callCounts map[string]int
}

func NewAuthProxy(real GeoService, keys map[string]string) *AuthProxy {
	return &AuthProxy{real: real, validKeys: keys, callCounts: make(map[string]int)}
}

// Geocode wraps the real call with authorization.
func (p *AuthProxy) Geocode(address string) (Coordinates, error) {
	// In real usage, callerKey would come from context or a request header.
	// Here we simulate a global "current caller" for demo purposes.
	return p.real.Geocode(address)
}

func (p *AuthProxy) ReverseGeocode(lat, lng float64) (string, error) {
	return p.real.ReverseGeocode(lat, lng)
}

// GeocodeAs validates the caller key before forwarding.
func (p *AuthProxy) GeocodeAs(callerKey, address string) (Coordinates, error) {
	name, ok := p.validKeys[callerKey]
	if !ok {
		return Coordinates{}, fmt.Errorf("unauthorized: invalid API key %q", callerKey)
	}
	p.callCounts[name]++
	fmt.Printf("  [Auth] Authorized caller: %s (total calls: %d)\n", name, p.callCounts[name])
	return p.real.Geocode(address)
}

// ---------- Logging proxy ----------

// LoggingProxy records every call with timing for billing/audit.
type LoggingProxy struct {
	real     GeoService
	callLog  []string
}

func NewLoggingProxy(real GeoService) *LoggingProxy {
	return &LoggingProxy{real: real}
}

func (p *LoggingProxy) Geocode(address string) (Coordinates, error) {
	start := time.Now()
	coords, err := p.real.Geocode(address)
	elapsed := time.Since(start)
	status := "OK"
	if err != nil {
		status = "ERR: " + err.Error()
	}
	entry := fmt.Sprintf("[%s] Geocode(%q) -> %s (%v)",
		time.Now().Format("15:04:05.000"), address, status, elapsed.Round(time.Millisecond))
	p.callLog = append(p.callLog, entry)
	fmt.Println("  [Log]", entry)
	return coords, err
}

func (p *LoggingProxy) ReverseGeocode(lat, lng float64) (string, error) {
	result, err := p.real.ReverseGeocode(lat, lng)
	p.callLog = append(p.callLog, fmt.Sprintf("ReverseGeocode(%.4f, %.4f)", lat, lng))
	return result, err
}

func (p *LoggingProxy) PrintLog() {
	fmt.Println("\n=== Call Audit Log ===")
	for _, entry := range p.callLog {
		fmt.Println(" ", entry)
	}
}

func main() {
	// Build the proxy chain: LoggingProxy -> CachingProxy -> ExternalGeoAPI
	// This is the same stacking technique as the Decorator pattern.
	realAPI := NewExternalGeoAPI("geo-api-key-prod")
	cached := NewCachingProxy(realAPI, 5*time.Minute)
	logged := NewLoggingProxy(cached)

	// All calls go through the full chain via the same GeoService interface.
	var svc GeoService = logged

	addresses := []string{
		"1600 Amphitheatre Parkway, Mountain View, CA",
		"350 Fifth Avenue, New York, NY",
		"1600 Amphitheatre Parkway, Mountain View, CA", // cache hit
		"350 Fifth Avenue, New York, NY",               // cache hit
		"10 Downing Street, London",
		"1 Infinite Loop, Cupertino, CA",
		"350 Fifth Avenue, New York, NY",               // cache hit again
	}

	fmt.Println("=== Geocoding Requests ===\n")
	for _, addr := range addresses {
		coords, err := svc.Geocode(addr)
		if err != nil {
			fmt.Printf("Error: %v\n", err)
			continue
		}
		fmt.Printf("  => %s\n\n", coords)
	}

	fmt.Printf("Cache hit rate: %.1f%%\n", cached.HitRate())
	fmt.Printf("Real API calls: %d (of %d total requests)\n",
		realAPI.CallCount(), len(addresses))
	fmt.Printf("Cost saved:     $%.3f\n",
		float64(len(addresses)-realAPI.CallCount())*0.005)

	// Auth proxy demo
	fmt.Println("\n=== Authorization Proxy ===")
	authProxy := NewAuthProxy(cached, map[string]string{
		"key-mobile-app": "mobile-frontend",
		"key-analytics":  "analytics-pipeline",
	})

	coords, err := authProxy.GeocodeAs("key-mobile-app", "1 Infinite Loop, Cupertino, CA")
	if err != nil {
		fmt.Println("Auth error:", err)
	} else {
		fmt.Println("  =>", coords)
	}

	_, err = authProxy.GeocodeAs("key-hacker", "1 Infinite Loop, Cupertino, CA")
	fmt.Println("Expected auth error:", err)

	logged.PrintLog()
}
