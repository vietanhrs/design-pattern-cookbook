package main

import (
	"fmt"
	"strings"
	"time"
)

// Template Method Pattern
// Scenario: Data ETL (Extract, Transform, Load) pipeline
// Problem: Multiple data sources (CSV files, JSON APIs, SQL databases) share the
// same ETL skeleton: connect -> extract -> validate -> transform -> load -> disconnect.
// Only the concrete steps differ per source. Copy-pasting the skeleton across
// importers leads to divergence when the orchestration logic changes.
//
// Go approach: Go has no abstract classes, so the template method is expressed via
// an interface of "hook" methods plus a standalone RunETL function that calls them
// in order. This is the idiomatic Go alternative: composition via interfaces rather
// than inheritance. A base struct (BaseETL) provides default no-op implementations
// so concrete types only override what they need. The invariant skeleton lives in
// RunETL — callers call that function, not the hooks directly.

// ---------- ETL types ----------

type Record map[string]string

type ETLResult struct {
	Source      string
	Extracted   int
	Transformed int
	Loaded      int
	Skipped     int
	Duration    time.Duration
	Errors      []string
}

func (r ETLResult) String() string {
	return fmt.Sprintf(
		"source=%-12s extracted=%d transformed=%d loaded=%d skipped=%d duration=%s errors=%d",
		r.Source, r.Extracted, r.Transformed, r.Loaded, r.Skipped,
		r.Duration.Round(time.Millisecond), len(r.Errors),
	)
}

// ---------- ETLPipeline interface (the "abstract class") ----------

// ETLPipeline defines the hooks that concrete importers must implement.
// Each step is a discrete override point; the skeleton is in RunETL below.
type ETLPipeline interface {
	// SourceName returns a display name for logging.
	SourceName() string
	// Connect initialises the connection (DB pool, HTTP client, file handle).
	Connect() error
	// Extract fetches raw records from the source.
	Extract() ([]Record, error)
	// Validate returns true if the record should be processed.
	Validate(r Record) bool
	// Transform converts a raw record into the canonical form.
	Transform(r Record) (Record, error)
	// Load persists a single transformed record.
	Load(r Record) error
	// Disconnect tears down the connection.
	Disconnect()
	// OnError is called for every per-record error (logging, alerting, etc.).
	OnError(stage string, r Record, err error)
}

// ---------- RunETL — the template method (invariant skeleton) ----------

// RunETL orchestrates the pipeline in a fixed order. Concrete implementations
// customise behaviour by implementing the ETLPipeline hooks.
func RunETL(p ETLPipeline) ETLResult {
	start := time.Now()
	result := ETLResult{Source: p.SourceName()}

	fmt.Printf("[%s] connecting...\n", p.SourceName())
	if err := p.Connect(); err != nil {
		result.Errors = append(result.Errors, fmt.Sprintf("connect: %v", err))
		return result
	}
	defer func() {
		fmt.Printf("[%s] disconnecting...\n", p.SourceName())
		p.Disconnect()
	}()

	fmt.Printf("[%s] extracting...\n", p.SourceName())
	records, err := p.Extract()
	if err != nil {
		result.Errors = append(result.Errors, fmt.Sprintf("extract: %v", err))
		return result
	}
	result.Extracted = len(records)
	fmt.Printf("[%s] extracted %d records\n", p.SourceName(), result.Extracted)

	for _, raw := range records {
		if !p.Validate(raw) {
			result.Skipped++
			continue
		}
		transformed, err := p.Transform(raw)
		if err != nil {
			p.OnError("transform", raw, err)
			result.Errors = append(result.Errors, err.Error())
			result.Skipped++
			continue
		}
		result.Transformed++
		if err := p.Load(transformed); err != nil {
			p.OnError("load", transformed, err)
			result.Errors = append(result.Errors, err.Error())
			result.Skipped++
			continue
		}
		result.Loaded++
	}

	result.Duration = time.Since(start)
	fmt.Printf("[%s] done: %s\n", p.SourceName(), result)
	return result
}

// ---------- BaseETL — default (no-op) hook implementations ----------

// BaseETL provides sensible defaults so concrete types only override what they need.
type BaseETL struct{}

func (b *BaseETL) Connect() error                        { return nil }
func (b *BaseETL) Disconnect()                           {}
func (b *BaseETL) Validate(_ Record) bool                { return true }
func (b *BaseETL) OnError(stage string, _ Record, err error) {
	fmt.Printf("  [error] stage=%s err=%v\n", stage, err)
}

// ---------- Concrete Pipelines ----------

// CSVImporter reads product records from a simulated CSV source.
type CSVImporter struct {
	BaseETL
	rawData string // simulated file content
	rows    [][]string
}

func NewCSVImporter(data string) *CSVImporter { return &CSVImporter{rawData: data} }

func (c *CSVImporter) SourceName() string { return "csv-products" }

func (c *CSVImporter) Connect() error {
	fmt.Printf("  [%s] parsing CSV data\n", c.SourceName())
	lines := strings.Split(strings.TrimSpace(c.rawData), "\n")
	c.rows = make([][]string, 0, len(lines)-1)
	for _, line := range lines[1:] { // skip header
		c.rows = append(c.rows, strings.Split(line, ","))
	}
	return nil
}

func (c *CSVImporter) Extract() ([]Record, error) {
	records := make([]Record, 0, len(c.rows))
	for _, cols := range c.rows {
		if len(cols) < 3 {
			continue
		}
		records = append(records, Record{"id": cols[0], "name": cols[1], "price": cols[2]})
	}
	return records, nil
}

func (c *CSVImporter) Validate(r Record) bool {
	return r["id"] != "" && r["name"] != "" && r["price"] != ""
}

func (c *CSVImporter) Transform(r Record) (Record, error) {
	return Record{
		"product_id":   strings.ToUpper(r["id"]),
		"display_name": strings.TrimSpace(r["name"]),
		"price_usd":    strings.TrimSpace(r["price"]),
		"ingested_at":  time.Now().Format(time.RFC3339),
	}, nil
}

func (c *CSVImporter) Load(r Record) error {
	fmt.Printf("  [%s] loaded product %s: %s @ $%s\n",
		c.SourceName(), r["product_id"], r["display_name"], r["price_usd"])
	return nil
}

// APIImporter fetches user records from a simulated REST API.
type APIImporter struct {
	BaseETL
	endpoint string
	apiKey   string
	store    []Record // simulated response payload
}

func NewAPIImporter(endpoint, apiKey string) *APIImporter {
	return &APIImporter{endpoint: endpoint, apiKey: apiKey}
}

func (a *APIImporter) SourceName() string { return "api-users" }

func (a *APIImporter) Connect() error {
	if a.apiKey == "" {
		return fmt.Errorf("API key is required")
	}
	fmt.Printf("  [%s] authenticated with key %s...\n", a.SourceName(), a.apiKey[:4]+"****")
	return nil
}

func (a *APIImporter) Extract() ([]Record, error) {
	fmt.Printf("  [%s] GET %s?page=1\n", a.SourceName(), a.endpoint)
	// Simulated API response.
	a.store = []Record{
		{"user_id": "u1", "email": "alice@example.com", "role": "admin", "active": "true"},
		{"user_id": "u2", "email": "bob@example.com", "role": "editor", "active": "true"},
		{"user_id": "u3", "email": "", "role": "viewer", "active": "false"},  // invalid
		{"user_id": "u4", "email": "carol@example.com", "role": "admin", "active": "true"},
	}
	return a.store, nil
}

func (a *APIImporter) Validate(r Record) bool {
	return r["email"] != "" && r["active"] == "true"
}

func (a *APIImporter) Transform(r Record) (Record, error) {
	return Record{
		"id":    r["user_id"],
		"email": strings.ToLower(r["email"]),
		"role":  r["role"],
	}, nil
}

func (a *APIImporter) Load(r Record) error {
	fmt.Printf("  [%s] upserted user %s (%s) as %s\n",
		a.SourceName(), r["id"], r["email"], r["role"])
	return nil
}

// SQLImporter reads order records from a simulated SQL query.
type SQLImporter struct {
	BaseETL
	dsn  string
	rows []Record
}

func NewSQLImporter(dsn string) *SQLImporter { return &SQLImporter{dsn: dsn} }

func (s *SQLImporter) SourceName() string { return "sql-orders" }

func (s *SQLImporter) Connect() error {
	fmt.Printf("  [%s] connecting to %s\n", s.SourceName(), s.dsn)
	return nil
}

func (s *SQLImporter) Extract() ([]Record, error) {
	fmt.Printf("  [%s] SELECT * FROM orders WHERE status='pending'\n", s.SourceName())
	s.rows = []Record{
		{"order_id": "o100", "customer": "alice", "total": "49.99", "status": "pending"},
		{"order_id": "o101", "customer": "bob", "total": "invalid", "status": "pending"},
		{"order_id": "o102", "customer": "carol", "total": "129.00", "status": "pending"},
	}
	return s.rows, nil
}

func (s *SQLImporter) Transform(r Record) (Record, error) {
	if r["total"] == "invalid" {
		return nil, fmt.Errorf("order %s: unparseable total %q", r["order_id"], r["total"])
	}
	return Record{
		"order_id": r["order_id"],
		"customer": r["customer"],
		"total":    r["total"],
		"exported": time.Now().Format(time.RFC3339),
	}, nil
}

func (s *SQLImporter) Load(r Record) error {
	fmt.Printf("  [%s] exported order %s for %s ($%s)\n",
		s.SourceName(), r["order_id"], r["customer"], r["total"])
	return nil
}

func (s *SQLImporter) Disconnect() {
	fmt.Printf("  [%s] closing DB connection\n", s.SourceName())
}

// ---------- main ----------

func main() {
	fmt.Println("=== Template Method Pattern: ETL Pipeline ===\n")

	pipelines := []ETLPipeline{
		NewCSVImporter("id,name,price\nP001,Widget Alpha,9.99\nP002,Widget Beta,14.99\nP003,Gadget X,24.99"),
		NewAPIImporter("https://api.example.com/users", "sk-demo-key"),
		NewSQLImporter("postgres://app:pass@db:5432/orders"),
	}

	var results []ETLResult
	for _, p := range pipelines {
		fmt.Printf("\n--- Running pipeline: %s ---\n", p.SourceName())
		results = append(results, RunETL(p))
	}

	fmt.Println("\n=== Summary ===")
	totalLoaded := 0
	for _, r := range results {
		fmt.Printf("  %s\n", r)
		totalLoaded += r.Loaded
	}
	fmt.Printf("  Total records loaded: %d\n", totalLoaded)
}
