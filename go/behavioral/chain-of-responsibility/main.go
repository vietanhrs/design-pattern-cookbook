package main

import (
	"fmt"
	"strings"
	"time"
)

// Chain of Responsibility Pattern
// Scenario: API gateway request validation pipeline
// Problem: Each incoming API request must pass through multiple validation stages:
// schema validation, authentication, authorization, rate limiting, and payload
// sanitisation. Each stage either passes the request to the next handler or
// short-circuits with an error. Hardcoding all stages in one function creates
// a monolithic validator that's hard to reorder, extend, or test.
//
// Go approach: Each handler is a struct that holds a reference to the next handler
// in the chain. A functional variant (similar to http.Handler middleware) is also
// shown. Both approaches avoid inheritance — they compose via interface embedding.

// ---------- Request / Response ----------

type APIRequest struct {
	Method      string
	Path        string
	Headers     map[string]string
	Body        string
	Timestamp   time.Time
	// Populated by handlers as the request flows through the chain.
	CallerID    string
	Permissions []string
}

type APIResponse struct {
	StatusCode int
	Body       string
	HandledBy  string
}

func (r APIResponse) String() string {
	return fmt.Sprintf("HTTP %d | by=%s | body=%s", r.StatusCode, r.HandledBy, r.Body)
}

// ---------- Handler interface ----------

// Handler is the chain link — each handler decides to process and/or forward.
type Handler interface {
	Handle(req *APIRequest) APIResponse
	SetNext(h Handler) Handler // fluent setter; returns the next handler for chaining
}

// ---------- BaseHandler provides SetNext/next wiring (embedded in concrete handlers) ----------

// BaseHandler is embedded in concrete handlers to avoid repeating next-field boilerplate.
type BaseHandler struct {
	next Handler
	name string
}

func (b *BaseHandler) SetNext(h Handler) Handler {
	b.next = h
	return h
}

// PassToNext forwards to the next handler, or returns 200 if end of chain.
func (b *BaseHandler) PassToNext(req *APIRequest) APIResponse {
	if b.next != nil {
		return b.next.Handle(req)
	}
	// End of chain — request fully processed.
	return APIResponse{StatusCode: 200, Body: `{"status":"ok"}`, HandledBy: "endpoint"}
}

// ---------- Concrete handlers ----------

// SchemaValidator checks that required headers and body format are present.
type SchemaValidator struct{ BaseHandler }

func (h *SchemaValidator) Handle(req *APIRequest) APIResponse {
	fmt.Printf("  [SchemaValidator] Checking request schema...\n")
	if req.Method == "" || req.Path == "" {
		return APIResponse{StatusCode: 400, Body: `{"error":"missing method or path"}`, HandledBy: "SchemaValidator"}
	}
	if req.Method == "POST" && strings.TrimSpace(req.Body) == "" {
		return APIResponse{StatusCode: 400, Body: `{"error":"POST body is required"}`, HandledBy: "SchemaValidator"}
	}
	if req.Headers["Content-Type"] == "" && req.Method != "GET" {
		return APIResponse{StatusCode: 415, Body: `{"error":"Content-Type header required"}`, HandledBy: "SchemaValidator"}
	}
	fmt.Printf("  [SchemaValidator] OK\n")
	return h.PassToNext(req)
}

// AuthenticationHandler verifies the bearer token.
type AuthenticationHandler struct {
	BaseHandler
	validTokens map[string]string // token -> callerID
}

func NewAuthHandler(tokens map[string]string) *AuthenticationHandler {
	return &AuthenticationHandler{validTokens: tokens}
}

func (h *AuthenticationHandler) Handle(req *APIRequest) APIResponse {
	fmt.Printf("  [Authentication] Verifying token...\n")
	authHeader := req.Headers["Authorization"]
	token := strings.TrimPrefix(authHeader, "Bearer ")
	if token == "" {
		return APIResponse{StatusCode: 401, Body: `{"error":"missing Authorization header"}`, HandledBy: "Authentication"}
	}
	callerID, ok := h.validTokens[token]
	if !ok {
		return APIResponse{StatusCode: 401, Body: `{"error":"invalid token"}`, HandledBy: "Authentication"}
	}
	req.CallerID = callerID
	fmt.Printf("  [Authentication] Authenticated as %s\n", callerID)
	return h.PassToNext(req)
}

// AuthorizationHandler checks that the caller has permission for the route.
type AuthorizationHandler struct {
	BaseHandler
	// routeACL maps path prefixes to required permissions.
	routeACL map[string]string
	// callerPerms maps callerID to their permission set.
	callerPerms map[string][]string
}

func NewAuthzHandler(acl map[string]string, perms map[string][]string) *AuthorizationHandler {
	return &AuthorizationHandler{routeACL: acl, callerPerms: perms}
}

func (h *AuthorizationHandler) Handle(req *APIRequest) APIResponse {
	fmt.Printf("  [Authorization] Checking permissions for %s...\n", req.CallerID)
	var requiredPerm string
	for prefix, perm := range h.routeACL {
		if strings.HasPrefix(req.Path, prefix) {
			requiredPerm = perm
			break
		}
	}
	if requiredPerm == "" {
		return h.PassToNext(req) // public route — no permission needed
	}
	callerPerms := h.callerPerms[req.CallerID]
	for _, p := range callerPerms {
		if p == requiredPerm {
			req.Permissions = callerPerms
			fmt.Printf("  [Authorization] Granted (%s)\n", requiredPerm)
			return h.PassToNext(req)
		}
	}
	return APIResponse{StatusCode: 403,
		Body:      fmt.Sprintf(`{"error":"forbidden: requires %s permission"}`, requiredPerm),
		HandledBy: "Authorization"}
}

// RateLimiter enforces per-caller request quotas.
type RateLimiter struct {
	BaseHandler
	maxRequests int
	counts      map[string]int
	windowStart time.Time
}

func NewRateLimiter(maxReqPerSec int) *RateLimiter {
	return &RateLimiter{
		maxRequests: maxReqPerSec,
		counts:      make(map[string]int),
		windowStart: time.Now(),
	}
}

func (h *RateLimiter) Handle(req *APIRequest) APIResponse {
	if time.Since(h.windowStart) > time.Second {
		h.counts = make(map[string]int)
		h.windowStart = time.Now()
	}
	h.counts[req.CallerID]++
	fmt.Printf("  [RateLimiter] %s: %d/%d req this window\n",
		req.CallerID, h.counts[req.CallerID], h.maxRequests)
	if h.counts[req.CallerID] > h.maxRequests {
		return APIResponse{
			StatusCode: 429,
			Body:       `{"error":"rate limit exceeded","retry_after":1}`,
			HandledBy:  "RateLimiter",
		}
	}
	return h.PassToNext(req)
}

// PayloadSanitiser removes dangerous content from request bodies.
type PayloadSanitiser struct{ BaseHandler }

func (h *PayloadSanitiser) Handle(req *APIRequest) APIResponse {
	fmt.Printf("  [PayloadSanitiser] Sanitising body...\n")
	// Remove script tags and null bytes (simplified).
	req.Body = strings.ReplaceAll(req.Body, "<script>", "")
	req.Body = strings.ReplaceAll(req.Body, "</script>", "")
	req.Body = strings.ReplaceAll(req.Body, "\x00", "")
	return h.PassToNext(req)
}

// ---------- Chain builder ----------

// BuildGatewayChain wires handlers in order and returns the head of the chain.
// The chain is: Schema -> Auth(n) -> Authz -> RateLimit -> Sanitise -> endpoint
func BuildGatewayChain() Handler {
	schema := &SchemaValidator{}
	authn := NewAuthHandler(map[string]string{
		"token-svc-a": "service-a",
		"token-svc-b": "service-b",
		"token-admin": "admin",
	})
	authz := NewAuthzHandler(
		map[string]string{
			"/admin": "admin:write",
			"/data":  "data:read",
		},
		map[string][]string{
			"service-a": {"data:read"},
			"service-b": {"data:read", "data:write"},
			"admin":     {"data:read", "data:write", "admin:write"},
		},
	)
	rateLimit := NewRateLimiter(3)
	sanitiser := &PayloadSanitiser{}

	// Fluent chain wiring — SetNext returns the next handler so calls can be chained.
	schema.SetNext(authn).SetNext(authz).SetNext(rateLimit).SetNext(sanitiser)

	return schema // return the head
}

func printResult(label string, resp APIResponse) {
	fmt.Printf("Result [%s]: %s\n\n", label, resp)
}

func main() {
	chain := BuildGatewayChain()

	fmt.Println("=== API Gateway Chain of Responsibility ===\n")

	// 1. Valid GET request
	fmt.Println("--- 1. Valid GET /data ---")
	resp := chain.Handle(&APIRequest{
		Method:  "GET",
		Path:    "/data/users",
		Headers: map[string]string{"Authorization": "Bearer token-svc-a"},
	})
	printResult("valid GET", resp)

	// 2. Missing Content-Type on POST
	fmt.Println("--- 2. POST missing Content-Type ---")
	resp = chain.Handle(&APIRequest{
		Method:  "POST",
		Path:    "/data/users",
		Headers: map[string]string{"Authorization": "Bearer token-svc-a"},
		Body:    `{"name":"Alice"}`,
	})
	printResult("missing Content-Type", resp)

	// 3. Invalid token
	fmt.Println("--- 3. Invalid auth token ---")
	resp = chain.Handle(&APIRequest{
		Method:  "GET",
		Path:    "/data/users",
		Headers: map[string]string{"Authorization": "Bearer bad-token"},
	})
	printResult("bad token", resp)

	// 4. Insufficient permissions (service-a tries /admin)
	fmt.Println("--- 4. Insufficient permissions ---")
	resp = chain.Handle(&APIRequest{
		Method:  "POST",
		Path:    "/admin/settings",
		Headers: map[string]string{"Authorization": "Bearer token-svc-a", "Content-Type": "application/json"},
		Body:    `{"key":"value"}`,
	})
	printResult("forbidden", resp)

	// 5. Rate limit exceeded
	fmt.Println("--- 5. Rate limit (4 rapid requests, limit=3) ---")
	for i := 1; i <= 4; i++ {
		fmt.Printf("\n  attempt %d:\n", i)
		resp = chain.Handle(&APIRequest{
			Method:  "GET",
			Path:    "/data/reports",
			Headers: map[string]string{"Authorization": "Bearer token-svc-b"},
		})
		fmt.Printf("  Status: %d\n", resp.StatusCode)
	}
}
