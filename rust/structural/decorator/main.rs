// Decorator Pattern — HTTP Middleware Pipeline
//
// Problem: An HTTP server needs cross-cutting concerns (logging, authentication,
// rate limiting, compression, CORS) applied to handlers. These concerns should
// be composable and stackable without modifying the core handler logic.
//
// Rust angle: Each middleware wraps the previous handler via Box<dyn HttpHandler>.
// Ownership is transferred into the decorator, forming a chain of owned objects.
// Unlike OOP languages with virtual dispatch overhead at every level, Rust's
// monomorphization can often inline the chain when types are known at compile time.
// Here we use Box<dyn Trait> for runtime composability.

use std::collections::HashMap;
use std::time::{Duration, Instant};

// ── HTTP request/response model ───────────────────────────────────────────────

#[derive(Debug, Clone)]
pub struct HttpRequest {
    pub method: String,
    pub path: String,
    pub headers: HashMap<String, String>,
    pub body: Vec<u8>,
    pub remote_addr: String,
}

impl HttpRequest {
    pub fn new(method: &str, path: &str) -> Self {
        HttpRequest {
            method: method.to_string(),
            path: path.to_string(),
            headers: HashMap::new(),
            body: Vec::new(),
            remote_addr: "127.0.0.1".to_string(),
        }
    }

    pub fn header(mut self, key: &str, value: &str) -> Self {
        self.headers.insert(key.to_string(), value.to_string());
        self
    }

    pub fn body(mut self, data: &[u8]) -> Self {
        self.body = data.to_vec();
        self
    }

    pub fn from(mut self, addr: &str) -> Self {
        self.remote_addr = addr.to_string();
        self
    }
}

#[derive(Debug, Clone)]
pub struct HttpResponse {
    pub status: u16,
    pub headers: HashMap<String, String>,
    pub body: Vec<u8>,
}

impl HttpResponse {
    pub fn ok(body: &str) -> Self {
        let mut headers = HashMap::new();
        headers.insert("Content-Type".into(), "application/json".into());
        HttpResponse { status: 200, headers, body: body.as_bytes().to_vec() }
    }

    pub fn error(status: u16, message: &str) -> Self {
        let mut headers = HashMap::new();
        headers.insert("Content-Type".into(), "application/json".into());
        let body = format!(r#"{{"error": "{}"}}"#, message);
        HttpResponse { status, headers, body: body.into_bytes() }
    }

    pub fn with_header(mut self, key: &str, value: &str) -> Self {
        self.headers.insert(key.to_string(), value.to_string());
        self
    }
}

// ── Component trait ───────────────────────────────────────────────────────────

pub trait HttpHandler: Send + Sync {
    fn handle(&self, req: &HttpRequest) -> HttpResponse;
    fn name(&self) -> &str;
}

// ── Concrete Handler (the real logic) ────────────────────────────────────────

pub struct ApiHandler {
    routes: HashMap<String, String>,
}

impl ApiHandler {
    pub fn new() -> Self {
        let mut routes = HashMap::new();
        routes.insert("/api/users".into(), r#"{"users": [{"id": 1, "name": "Alice"}, {"id": 2, "name": "Bob"}]}"#.into());
        routes.insert("/api/products".into(), r#"{"products": [{"id": 1, "name": "Widget", "price": 9.99}]}"#.into());
        routes.insert("/api/health".into(), r#"{"status": "ok", "version": "2.4.1"}"#.into());
        ApiHandler { routes }
    }
}

impl HttpHandler for ApiHandler {
    fn handle(&self, req: &HttpRequest) -> HttpResponse {
        match self.routes.get(&req.path) {
            Some(data) => HttpResponse::ok(data),
            None => HttpResponse::error(404, &format!("Route not found: {}", req.path)),
        }
    }
    fn name(&self) -> &str { "ApiHandler" }
}

// ── Decorators ────────────────────────────────────────────────────────────────

// Logging Middleware
pub struct LoggingMiddleware {
    inner: Box<dyn HttpHandler>,  // Owns the next handler in the chain
    log_bodies: bool,
}

impl LoggingMiddleware {
    pub fn new(inner: Box<dyn HttpHandler>, log_bodies: bool) -> Self {
        LoggingMiddleware { inner, log_bodies }
    }
}

impl HttpHandler for LoggingMiddleware {
    fn handle(&self, req: &HttpRequest) -> HttpResponse {
        let start = Instant::now();
        println!("[LOG] --> {} {} from {}", req.method, req.path, req.remote_addr);
        if self.log_bodies && !req.body.is_empty() {
            println!("[LOG]     Body: {} bytes", req.body.len());
        }

        let resp = self.inner.handle(req);  // Delegate to next handler

        let elapsed = start.elapsed();
        println!("[LOG] <-- {} {} {}ms", req.path, resp.status, elapsed.as_millis());
        resp
    }
    fn name(&self) -> &str { "LoggingMiddleware" }
}

// Authentication Middleware
pub struct AuthMiddleware {
    inner: Box<dyn HttpHandler>,
    valid_tokens: HashMap<String, String>, // token -> username
    public_paths: Vec<String>,
}

impl AuthMiddleware {
    pub fn new(inner: Box<dyn HttpHandler>, valid_tokens: HashMap<String, String>, public_paths: Vec<&str>) -> Self {
        AuthMiddleware {
            inner,
            valid_tokens,
            public_paths: public_paths.into_iter().map(String::from).collect(),
        }
    }

    fn is_public(&self, path: &str) -> bool {
        self.public_paths.iter().any(|p| path.starts_with(p.as_str()))
    }
}

impl HttpHandler for AuthMiddleware {
    fn handle(&self, req: &HttpRequest) -> HttpResponse {
        if self.is_public(&req.path) {
            return self.inner.handle(req);
        }

        let auth_header = req.headers.get("Authorization").map(String::as_str).unwrap_or("");
        let token = auth_header.strip_prefix("Bearer ").unwrap_or("");

        match self.valid_tokens.get(token) {
            Some(username) => {
                println!("[Auth] Authenticated user: {}", username);
                // In a real system we'd inject the user into a request context
                self.inner.handle(req)
            }
            None => {
                println!("[Auth] Unauthorized: no valid token for {}", req.path);
                HttpResponse::error(401, "Unauthorized")
            }
        }
    }
    fn name(&self) -> &str { "AuthMiddleware" }
}

// Rate Limiting Middleware (simplified in-memory, single-threaded for demo)
pub struct RateLimitMiddleware {
    inner: Box<dyn HttpHandler>,
    requests_per_minute: u32,
    // In production: Arc<Mutex<HashMap<String, RateLimitState>>>
    request_count: std::cell::Cell<u32>,
    window_start: std::cell::Cell<Option<Instant>>,
}

impl RateLimitMiddleware {
    pub fn new(inner: Box<dyn HttpHandler>, rpm: u32) -> Self {
        RateLimitMiddleware {
            inner,
            requests_per_minute: rpm,
            request_count: std::cell::Cell::new(0),
            window_start: std::cell::Cell::new(None),
        }
    }
}

impl HttpHandler for RateLimitMiddleware {
    fn handle(&self, req: &HttpRequest) -> HttpResponse {
        let now = Instant::now();
        let window = Duration::from_secs(60);

        let reset = match self.window_start.get() {
            Some(start) if now.duration_since(start) < window => false,
            _ => true,
        };

        if reset {
            self.window_start.set(Some(now));
            self.request_count.set(0);
        }

        let count = self.request_count.get() + 1;
        self.request_count.set(count);

        if count > self.requests_per_minute {
            println!("[RateLimit] {} exceeded limit ({}req/min)", req.remote_addr, self.requests_per_minute);
            return HttpResponse::error(429, "Too Many Requests")
                .with_header("Retry-After", "60");
        }

        println!("[RateLimit] {} — request {}/{}", req.remote_addr, count, self.requests_per_minute);
        self.inner.handle(req)
    }
    fn name(&self) -> &str { "RateLimitMiddleware" }
}

// Compression Middleware (simulates gzip — just reports in demo)
pub struct CompressionMiddleware {
    inner: Box<dyn HttpHandler>,
    min_size_bytes: usize,
}

impl CompressionMiddleware {
    pub fn new(inner: Box<dyn HttpHandler>, min_size_bytes: usize) -> Self {
        CompressionMiddleware { inner, min_size_bytes }
    }
}

impl HttpHandler for CompressionMiddleware {
    fn handle(&self, req: &HttpRequest) -> HttpResponse {
        let accepts_gzip = req.headers.get("Accept-Encoding")
            .map(|v| v.contains("gzip")).unwrap_or(false);

        let mut resp = self.inner.handle(req);

        if accepts_gzip && resp.body.len() >= self.min_size_bytes {
            let original = resp.body.len();
            // In production: actually compress. Here we simulate 60% reduction.
            let compressed_size = (original as f64 * 0.40) as usize;
            resp.headers.insert("Content-Encoding".into(), "gzip".into());
            resp.headers.insert("X-Original-Size".into(), original.to_string());
            println!("[Compress] {} -> {} bytes (gzip)", original, compressed_size);
        }

        resp
    }
    fn name(&self) -> &str { "CompressionMiddleware" }
}

fn print_response(resp: &HttpResponse) {
    println!("  Response: {} | Body: {} bytes", resp.status,
        String::from_utf8_lossy(&resp.body));
    println!("  Headers: {:?}\n", resp.headers.keys().collect::<Vec<_>>());
}

fn main() {
    println!("=== Decorator Pattern: HTTP Middleware Pipeline ===\n");

    // Build the middleware stack from innermost to outermost.
    // Each decorator owns the next, forming: Compress(Auth(RateLimit(Logger(Handler))))
    let mut valid_tokens = HashMap::new();
    valid_tokens.insert("tok-alice-secret".to_string(), "alice".to_string());
    valid_tokens.insert("tok-bob-secret".to_string(),   "bob".to_string());

    let handler: Box<dyn HttpHandler> = Box::new(
        CompressionMiddleware::new(
            Box::new(AuthMiddleware::new(
                Box::new(RateLimitMiddleware::new(
                    Box::new(LoggingMiddleware::new(
                        Box::new(ApiHandler::new()),
                        true,
                    )),
                    5,
                )),
                valid_tokens,
                vec!["/api/health"],
            )),
            512,
        )
    );

    // ── Test 1: public endpoint (no auth needed) ──────────────────────────────
    println!("=== Request 1: Public health check ===");
    let req1 = HttpRequest::new("GET", "/api/health");
    let resp1 = handler.handle(&req1);
    print_response(&resp1);

    // ── Test 2: authenticated request ─────────────────────────────────────────
    println!("=== Request 2: Authenticated user list ===");
    let req2 = HttpRequest::new("GET", "/api/users")
        .header("Authorization", "Bearer tok-alice-secret")
        .header("Accept-Encoding", "gzip, deflate");
    let resp2 = handler.handle(&req2);
    print_response(&resp2);

    // ── Test 3: missing auth token ────────────────────────────────────────────
    println!("=== Request 3: Unauthenticated request ===");
    let req3 = HttpRequest::new("GET", "/api/users");
    let resp3 = handler.handle(&req3);
    print_response(&resp3);

    // ── Test 4–8: exhaust rate limit ─────────────────────────────────────────
    println!("=== Requests 4-8: Rate limit stress test ===");
    for i in 4..=8 {
        println!("-- Request {} --", i);
        let req = HttpRequest::new("GET", "/api/health");
        let resp = handler.handle(&req);
        print_response(&resp);
    }
}
