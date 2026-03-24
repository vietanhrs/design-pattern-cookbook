package main

import (
	"fmt"
	"strings"
	"time"
)

// Decorator Pattern
// Scenario: HTTP handler middleware chain
// Problem: Cross-cutting concerns like authentication, request logging,
// rate-limiting, and response compression should be composable independently —
// without modifying the handler they wrap.
//
// Go approach: Go's http.Handler is the canonical example of the Decorator pattern
// in the standard library. Here we build our own miniature version to show the
// mechanics. Each middleware is a function that wraps a Handler, adding behaviour
// before/after the inner handler. Decorators compose via function wrapping —
// no inheritance needed.

// ---------- Core types ----------

// Request and Response simulate http.Request / http.ResponseWriter.
type Request struct {
	Method  string
	Path    string
	Headers map[string]string
	Body    string
	UserID  string // populated by auth middleware
}

type Response struct {
	StatusCode int
	Headers    map[string]string
	Body       string
}

func (r *Response) String() string {
	return fmt.Sprintf("HTTP %d | Body: %q | Headers: %v", r.StatusCode, r.Body, r.Headers)
}

// Handler is the component interface — the thing we're decorating.
type Handler interface {
	Handle(req Request) Response
}

// HandlerFunc is an adapter letting plain functions satisfy Handler.
type HandlerFunc func(Request) Response

func (f HandlerFunc) Handle(req Request) Response { return f(req) }

// ---------- Concrete component (the "real" handler) ----------

// UsersHandler handles /users requests.
var UsersHandler Handler = HandlerFunc(func(req Request) Response {
	switch req.Method {
	case "GET":
		return Response{
			StatusCode: 200,
			Headers:    map[string]string{"Content-Type": "application/json"},
			Body:       `{"users": [{"id": 1, "name": "Alice"}, {"id": 2, "name": "Bob"}]}`,
		}
	case "POST":
		return Response{
			StatusCode: 201,
			Headers:    map[string]string{"Content-Type": "application/json"},
			Body:       `{"id": 3, "name": "Charlie"}`,
		}
	default:
		return Response{StatusCode: 405, Body: "Method Not Allowed"}
	}
})

// ---------- Decorators (middleware) ----------

// WithLogging logs every request and its response time.
// This is a higher-order function that takes a Handler and returns a decorated Handler.
func WithLogging(inner Handler) Handler {
	return HandlerFunc(func(req Request) Response {
		start := time.Now()
		resp := inner.Handle(req)
		fmt.Printf("[LOG] %s %s -> %d (%v)\n",
			req.Method, req.Path, resp.StatusCode, time.Since(start).Round(time.Microsecond))
		return resp
	})
}

// WithAuth validates the Authorization header and populates req.UserID.
// Returns 401 immediately if credentials are missing or invalid.
func WithAuth(inner Handler) Handler {
	// In production this would verify a JWT or look up an API key.
	validTokens := map[string]string{
		"token-alice": "user-1",
		"token-bob":   "user-2",
		"admin-key":   "admin",
	}
	return HandlerFunc(func(req Request) Response {
		token := req.Headers["Authorization"]
		token = strings.TrimPrefix(token, "Bearer ")
		userID, ok := validTokens[token]
		if !ok {
			fmt.Printf("[AUTH] Rejected request to %s — invalid token\n", req.Path)
			return Response{StatusCode: 401, Body: `{"error":"unauthorized"}`}
		}
		fmt.Printf("[AUTH] Authenticated user %s\n", userID)
		req.UserID = userID
		return inner.Handle(req)
	})
}

// RateLimiter tracks request counts per user within a window.
type RateLimiter struct {
	inner    Handler
	maxRPS   int
	counts   map[string]int
	windowAt time.Time
}

func WithRateLimit(inner Handler, maxRPS int) Handler {
	return &RateLimiter{
		inner:    inner,
		maxRPS:   maxRPS,
		counts:   make(map[string]int),
		windowAt: time.Now(),
	}
}

func (r *RateLimiter) Handle(req Request) Response {
	// Reset window every second.
	if time.Since(r.windowAt) > time.Second {
		r.counts = make(map[string]int)
		r.windowAt = time.Now()
	}
	key := req.UserID
	if key == "" {
		key = req.Headers["X-Forwarded-For"]
	}
	r.counts[key]++
	if r.counts[key] > r.maxRPS {
		fmt.Printf("[RATE LIMIT] %s exceeded %d req/s\n", key, r.maxRPS)
		return Response{
			StatusCode: 429,
			Headers:    map[string]string{"Retry-After": "1"},
			Body:       `{"error":"rate limit exceeded"}`,
		}
	}
	fmt.Printf("[RATE LIMIT] %s: %d/%d req this second\n", key, r.counts[key], r.maxRPS)
	return r.inner.Handle(req)
}

// WithRecovery catches panics in the inner handler and returns 500.
func WithRecovery(inner Handler) Handler {
	return HandlerFunc(func(req Request) Response {
		defer func() {
			if r := recover(); r != nil {
				fmt.Printf("[RECOVERY] Panic recovered: %v\n", r)
			}
		}()
		return inner.Handle(req)
	})
}

// WithCORS injects CORS headers into every response.
func WithCORS(allowedOrigin string) func(Handler) Handler {
	// Returns a configurable middleware — a parameterised decorator.
	return func(inner Handler) Handler {
		return HandlerFunc(func(req Request) Response {
			resp := inner.Handle(req)
			if resp.Headers == nil {
				resp.Headers = make(map[string]string)
			}
			resp.Headers["Access-Control-Allow-Origin"] = allowedOrigin
			resp.Headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE"
			return resp
		})
	}
}

// ---------- Chaining helper ----------

// Chain applies a list of middleware to a handler, outermost first.
// Chain(h, A, B, C) produces A(B(C(h))), so A runs first.
func Chain(h Handler, middleware ...func(Handler) Handler) Handler {
	for i := len(middleware) - 1; i >= 0; i-- {
		h = middleware[i](h)
	}
	return h
}

func main() {
	// Build the middleware stack.
	// Execution order (outside → in): Logging → Recovery → CORS → Auth → RateLimit → Handler
	handler := Chain(
		UsersHandler,
		func(h Handler) Handler { return WithRateLimit(h, 3) },
		WithAuth,
		WithCORS("https://app.example.com"),
		WithRecovery,
		WithLogging,
	)

	fmt.Println("=== Request 1: Valid GET with auth ===")
	resp := handler.Handle(Request{
		Method:  "GET",
		Path:    "/users",
		Headers: map[string]string{"Authorization": "Bearer token-alice"},
	})
	fmt.Println("Response:", &resp)

	fmt.Println("\n=== Request 2: Missing auth token ===")
	resp = handler.Handle(Request{
		Method:  "POST",
		Path:    "/users",
		Body:    `{"name":"Dave"}`,
		Headers: map[string]string{},
	})
	fmt.Println("Response:", &resp)

	fmt.Println("\n=== Request 3: Rate limit test (same token, rapid requests) ===")
	for i := 1; i <= 5; i++ {
		fmt.Printf("\n-- attempt %d --\n", i)
		resp = handler.Handle(Request{
			Method:  "GET",
			Path:    "/users",
			Headers: map[string]string{"Authorization": "Bearer token-bob"},
		})
		fmt.Printf("Status: %d\n", resp.StatusCode)
	}

	// Demonstrate that decorators can be applied selectively.
	fmt.Println("\n=== Public endpoint (no auth required) ===")
	healthHandler := WithLogging(HandlerFunc(func(_ Request) Response {
		return Response{StatusCode: 200, Body: `{"status":"ok"}`}
	}))
	resp = healthHandler.Handle(Request{Method: "GET", Path: "/health"})
	fmt.Println("Response:", &resp)
}
