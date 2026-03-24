package main

import (
	"fmt"
	"strings"
	"time"
)

// Builder Pattern
// Scenario: Constructing complex HTTP API requests
// Problem: HTTP requests have many optional parts — headers, query params, body,
// auth, timeout, retry policy. A constructor with 10+ parameters is unreadable.
// Using a struct literal requires knowing all fields; defaults are hard to express.
//
// Go approach: Fluent builder with error accumulation. Errors from invalid steps
// propagate silently until Build() is called, keeping the call chain clean.
// A "Director" encodes common request shapes so callers don't repeat boilerplate.

// ---------- Product ----------

// APIRequest is the fully constructed product.
type APIRequest struct {
	method      string
	url         string
	headers     map[string]string
	queryParams map[string]string
	body        string
	timeout     time.Duration
	retries     int
	bearerToken string
}

func (r *APIRequest) String() string {
	var sb strings.Builder
	sb.WriteString(fmt.Sprintf("%s %s\n", r.method, r.url))
	if r.bearerToken != "" {
		sb.WriteString(fmt.Sprintf("  Authorization: Bearer %s...\n", r.bearerToken[:8]))
	}
	for k, v := range r.headers {
		sb.WriteString(fmt.Sprintf("  %s: %s\n", k, v))
	}
	if len(r.queryParams) > 0 {
		pairs := make([]string, 0, len(r.queryParams))
		for k, v := range r.queryParams {
			pairs = append(pairs, k+"="+v)
		}
		sb.WriteString(fmt.Sprintf("  Query: ?%s\n", strings.Join(pairs, "&")))
	}
	if r.body != "" {
		sb.WriteString(fmt.Sprintf("  Body: %s\n", r.body))
	}
	sb.WriteString(fmt.Sprintf("  Timeout: %v | Retries: %d", r.timeout, r.retries))
	return sb.String()
}

// ---------- Builder ----------

// RequestBuilder constructs an APIRequest step by step.
// Go idiom: pointer receiver returning *RequestBuilder enables method chaining.
// Errors are accumulated so the chain stays fluent; Build() surfaces them.
type RequestBuilder struct {
	req *APIRequest
	err error
}

func NewRequest(method, url string) *RequestBuilder {
	return &RequestBuilder{
		req: &APIRequest{
			method:      strings.ToUpper(method),
			url:         url,
			headers:     make(map[string]string),
			queryParams: make(map[string]string),
			timeout:     30 * time.Second,
		},
	}
}

// WithHeader adds an HTTP header.
func (b *RequestBuilder) WithHeader(key, value string) *RequestBuilder {
	if b.err == nil {
		b.req.headers[key] = value
	}
	return b
}

// WithQuery adds a URL query parameter.
func (b *RequestBuilder) WithQuery(key, value string) *RequestBuilder {
	if b.err == nil {
		b.req.queryParams[key] = value
	}
	return b
}

// WithJSONBody sets the request body and Content-Type automatically.
func (b *RequestBuilder) WithJSONBody(body string) *RequestBuilder {
	if b.err == nil {
		b.req.body = body
		b.req.headers["Content-Type"] = "application/json"
	}
	return b
}

// WithBearerAuth sets the Authorization header.
func (b *RequestBuilder) WithBearerAuth(token string) *RequestBuilder {
	if b.err == nil {
		b.req.bearerToken = token
	}
	return b
}

// WithTimeout sets the request timeout; rejects non-positive values.
func (b *RequestBuilder) WithTimeout(d time.Duration) *RequestBuilder {
	if b.err == nil {
		if d <= 0 {
			b.err = fmt.Errorf("timeout must be > 0, got %v", d)
			return b
		}
		b.req.timeout = d
	}
	return b
}

// WithRetries sets the retry count; rejects negative values.
func (b *RequestBuilder) WithRetries(n int) *RequestBuilder {
	if b.err == nil {
		if n < 0 {
			b.err = fmt.Errorf("retries must be >= 0, got %d", n)
			return b
		}
		b.req.retries = n
	}
	return b
}

// Build validates the accumulated state and returns the finished request.
func (b *RequestBuilder) Build() (*APIRequest, error) {
	if b.err != nil {
		return nil, b.err
	}
	if b.req.url == "" {
		return nil, fmt.Errorf("URL is required")
	}
	// Return a copy so the builder can be reused safely.
	req := *b.req
	return &req, nil
}

// ---------- Director ----------

// APIClient encodes common request-building patterns (the "Director" role).
// It reuses RequestBuilder internally but hides the repetitive boilerplate.
type APIClient struct {
	baseURL string
	token   string
}

func NewAPIClient(baseURL, token string) *APIClient {
	return &APIClient{baseURL: baseURL, token: token}
}

// ListRequest builds a paginated GET request for a collection resource.
func (c *APIClient) ListRequest(resource string, page, pageSize int) (*APIRequest, error) {
	return NewRequest("GET", c.baseURL+"/"+resource).
		WithBearerAuth(c.token).
		WithHeader("Accept", "application/json").
		WithQuery("page", fmt.Sprintf("%d", page)).
		WithQuery("page_size", fmt.Sprintf("%d", pageSize)).
		WithTimeout(10 * time.Second).
		Build()
}

// CreateRequest builds a POST request with a JSON body and retry policy.
func (c *APIClient) CreateRequest(resource, body string) (*APIRequest, error) {
	return NewRequest("POST", c.baseURL+"/"+resource).
		WithBearerAuth(c.token).
		WithHeader("Accept", "application/json").
		WithJSONBody(body).
		WithTimeout(30 * time.Second).
		WithRetries(3).
		Build()
}

func main() {
	// ---------- Manual builder usage — full control ----------
	req, err := NewRequest("GET", "https://api.example.com/users").
		WithBearerAuth("eyJhbGciOiJSUzI1NiJ9.payload").
		WithQuery("status", "active").
		WithQuery("role", "admin").
		WithHeader("X-Request-ID", "req-abc-123").
		WithHeader("Accept-Language", "en-US").
		WithTimeout(15 * time.Second).
		WithRetries(2).
		Build()
	if err != nil {
		fmt.Printf("build error: %v\n", err)
		return
	}
	fmt.Println("=== Manual GET request ===")
	fmt.Println(req)

	// ---------- Director usage — pre-defined patterns ----------
	client := NewAPIClient("https://api.example.com", "secret-token-xyz")

	listReq, _ := client.ListRequest("products", 2, 50)
	fmt.Println("\n=== List request (via Director) ===")
	fmt.Println(listReq)

	createReq, _ := client.CreateRequest("orders",
		`{"product_id":"p-99","quantity":3,"user_id":"u-42"}`)
	fmt.Println("\n=== Create request (via Director) ===")
	fmt.Println(createReq)

	// ---------- Error accumulation demo ----------
	// Invalid timeout is captured; subsequent steps run but are no-ops.
	// The error surfaces only at Build().
	_, err = NewRequest("DELETE", "https://api.example.com/cache").
		WithBearerAuth("token").
		WithTimeout(-5 * time.Second). // sets internal error
		WithRetries(2).                 // skipped silently
		Build()
	fmt.Printf("\nExpected build error: %v\n", err)
}
