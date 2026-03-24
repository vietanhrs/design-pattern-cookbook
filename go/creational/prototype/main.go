package main

import (
	"encoding/json"
	"fmt"
	"strings"
)

// Prototype Pattern
// Scenario: Server configuration management across environments
// Problem: Prod, staging, and dev configs share a large common baseline.
// Copying structs by value works for flat objects, but deep copy of nested
// maps/slices/pointers requires explicit cloning logic.
//
// Go approach: Go structs are value types — assignment copies shallow fields.
// For deep cloning, implement a Clone() method. A clean trick: marshal/unmarshal
// JSON to perform a generic deep copy (good for config-like data). For
// performance-critical paths, write explicit field-by-field copies.

// ---------- Product ----------

// TLSConfig holds TLS settings (pointer fields require explicit deep copy).
type TLSConfig struct {
	Enabled     bool
	CertFile    string
	KeyFile     string
	MinVersion  string
	CipherSuites []string
}

// Clone performs a deep copy of TLSConfig.
func (t *TLSConfig) Clone() *TLSConfig {
	if t == nil {
		return nil
	}
	c := *t // copy value fields
	// Deep copy the slice — a new backing array prevents shared mutation.
	c.CipherSuites = make([]string, len(t.CipherSuites))
	copy(c.CipherSuites, t.CipherSuites)
	return &c
}

// RateLimitConfig controls API throttling.
type RateLimitConfig struct {
	RequestsPerSecond int
	BurstSize         int
	BypassKeys        []string // API keys exempt from rate limiting
}

func (r *RateLimitConfig) Clone() *RateLimitConfig {
	if r == nil {
		return nil
	}
	c := *r
	c.BypassKeys = make([]string, len(r.BypassKeys))
	copy(c.BypassKeys, r.BypassKeys)
	return &c
}

// ServerConfig is the prototype — a fully specified server configuration
// that can be cloned and tweaked for different environments.
type ServerConfig struct {
	Name        string
	Host        string
	Port        int
	Environment string
	LogLevel    string
	Workers     int
	TLS         *TLSConfig
	RateLimit   *RateLimitConfig
	Features    map[string]bool // feature flags
	Tags        map[string]string
}

// Clone returns a deep copy of ServerConfig.
// All nested structs, slices, and maps get their own backing memory.
func (s *ServerConfig) Clone() *ServerConfig {
	// Start with a shallow copy of all value fields.
	c := *s

	// Deep copy pointer fields.
	c.TLS = s.TLS.Clone()
	c.RateLimit = s.RateLimit.Clone()

	// Deep copy maps — map assignment only copies the header (shared backing store).
	c.Features = make(map[string]bool, len(s.Features))
	for k, v := range s.Features {
		c.Features[k] = v
	}
	c.Tags = make(map[string]string, len(s.Tags))
	for k, v := range s.Tags {
		c.Tags[k] = v
	}
	return &c
}

// CloneViaJSON performs a generic deep copy using JSON round-trip.
// Slower but useful for config objects with arbitrary nested depth.
// Every field must be exported for this to work.
func CloneViaJSON(src *ServerConfig) (*ServerConfig, error) {
	data, err := json.Marshal(src)
	if err != nil {
		return nil, fmt.Errorf("marshal: %w", err)
	}
	var dst ServerConfig
	if err := json.Unmarshal(data, &dst); err != nil {
		return nil, fmt.Errorf("unmarshal: %w", err)
	}
	return &dst, nil
}

// ---------- Config registry (prototype manager) ----------

// ConfigRegistry stores named prototype configurations.
// Callers request a clone — they never receive the original.
type ConfigRegistry struct {
	prototypes map[string]*ServerConfig
}

func NewConfigRegistry() *ConfigRegistry {
	return &ConfigRegistry{prototypes: make(map[string]*ServerConfig)}
}

func (r *ConfigRegistry) Register(name string, cfg *ServerConfig) {
	// Store a clone so external mutations don't corrupt the prototype.
	r.prototypes[name] = cfg.Clone()
}

// Get returns a fresh clone of the named prototype.
// Returns an error rather than nil to force explicit error handling.
func (r *ConfigRegistry) Get(name string) (*ServerConfig, error) {
	proto, ok := r.prototypes[name]
	if !ok {
		return nil, fmt.Errorf("no prototype named %q (registered: %v)", name, r.names())
	}
	return proto.Clone(), nil
}

func (r *ConfigRegistry) names() []string {
	names := make([]string, 0, len(r.prototypes))
	for k := range r.prototypes {
		names = append(names, k)
	}
	return names
}

// ---------- Helpers ----------

func printConfig(label string, cfg *ServerConfig) {
	ciphers := "none"
	if cfg.TLS != nil && len(cfg.TLS.CipherSuites) > 0 {
		ciphers = strings.Join(cfg.TLS.CipherSuites, ", ")
	}
	flags := make([]string, 0, len(cfg.Features))
	for k, v := range cfg.Features {
		if v {
			flags = append(flags, k)
		}
	}
	fmt.Printf("--- %s ---\n", label)
	fmt.Printf("  Name: %s | Env: %s | %s:%d\n", cfg.Name, cfg.Environment, cfg.Host, cfg.Port)
	fmt.Printf("  Workers: %d | LogLevel: %s\n", cfg.Workers, cfg.LogLevel)
	fmt.Printf("  TLS: %v | Ciphers: %s\n", cfg.TLS != nil && cfg.TLS.Enabled, ciphers)
	fmt.Printf("  RPS: %d | Burst: %d\n", cfg.RateLimit.RequestsPerSecond, cfg.RateLimit.BurstSize)
	fmt.Printf("  Features: %v\n\n", flags)
}

func main() {
	// ---------- Define the base prototype ----------
	base := &ServerConfig{
		Name:        "api-server",
		Host:        "0.0.0.0",
		Port:        8080,
		Environment: "base",
		LogLevel:    "info",
		Workers:     4,
		TLS: &TLSConfig{
			Enabled:     true,
			CertFile:    "/etc/ssl/cert.pem",
			KeyFile:     "/etc/ssl/key.pem",
			MinVersion:  "TLS1.2",
			CipherSuites: []string{"TLS_ECDHE_RSA_WITH_AES_256_GCM_SHA384"},
		},
		RateLimit: &RateLimitConfig{
			RequestsPerSecond: 100,
			BurstSize:         200,
			BypassKeys:        []string{"internal-svc"},
		},
		Features: map[string]bool{
			"dark_mode":    true,
			"new_checkout": false,
			"beta_api":     false,
		},
		Tags: map[string]string{"team": "platform"},
	}

	registry := NewConfigRegistry()
	registry.Register("base", base)

	// ---------- Derive production config from base ----------
	prod, _ := registry.Get("base")
	prod.Name = "api-server-prod"
	prod.Environment = "production"
	prod.Workers = 32
	prod.LogLevel = "warn"
	prod.RateLimit.RequestsPerSecond = 1000
	prod.RateLimit.BurstSize = 2000
	prod.TLS.CipherSuites = append(prod.TLS.CipherSuites, "TLS_ECDHE_RSA_WITH_CHACHA20_POLY1305")
	prod.Features["new_checkout"] = true
	registry.Register("production", prod)

	// ---------- Derive staging config ----------
	staging, _ := registry.Get("base")
	staging.Name = "api-server-staging"
	staging.Environment = "staging"
	staging.Port = 8443
	staging.Workers = 8
	staging.Features["beta_api"] = true
	staging.Features["new_checkout"] = true
	staging.RateLimit.BypassKeys = append(staging.RateLimit.BypassKeys, "qa-automation")

	// ---------- Development: TLS off, verbose logging ----------
	dev, _ := registry.Get("base")
	dev.Name = "api-server-dev"
	dev.Environment = "development"
	dev.Host = "127.0.0.1"
	dev.Workers = 1
	dev.LogLevel = "debug"
	dev.TLS.Enabled = false
	dev.Features["beta_api"] = true

	// ---------- Verify mutations did NOT affect base prototype ----------
	original, _ := registry.Get("base")

	printConfig("base (prototype — must be unchanged)", original)
	printConfig("production", prod)
	printConfig("staging", staging)
	printConfig("development", dev)

	// ---------- Demonstrate JSON clone ----------
	jsonClone, err := CloneViaJSON(prod)
	if err != nil {
		fmt.Println("json clone error:", err)
		return
	}
	jsonClone.Name = "api-server-prod-canary"
	jsonClone.Workers = 2
	fmt.Printf("JSON clone: %s (prod workers still %d, canary workers %d)\n",
		jsonClone.Name, prod.Workers, jsonClone.Workers)
}
