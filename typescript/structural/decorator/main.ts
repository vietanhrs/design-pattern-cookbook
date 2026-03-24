/**
 * Decorator Pattern — HTTP Middleware Pipeline
 *
 * Problem: An HTTP handler needs cross-cutting concerns added dynamically:
 * authentication, rate limiting, request logging, response caching, and
 * error handling. Hard-coding these into handler logic violates SRP and
 * makes them impossible to compose or reorder.
 *
 * Solution: Wrap handlers with decorator objects that add behavior before/
 * after delegation. Decorators are stackable in any order.
 */

// ── Core types ────────────────────────────────────────────────────────────────

interface HttpRequest {
  method: string;
  path: string;
  headers: Record<string, string>;
  body?: unknown;
  userId?: string;
  startTime?: number;
}

interface HttpResponse {
  status: number;
  body: unknown;
  headers: Record<string, string>;
  cached?: boolean;
}

// ── Component interface ───────────────────────────────────────────────────────

interface RequestHandler {
  handle(request: HttpRequest): Promise<HttpResponse>;
}

// ── Concrete Component ────────────────────────────────────────────────────────

class ProductsApiHandler implements RequestHandler {
  async handle(request: HttpRequest): Promise<HttpResponse> {
    console.log(`[Handler] Processing ${request.method} ${request.path} for user ${request.userId}`);
    // Simulate business logic
    await new Promise((r) => setTimeout(r, 15));
    return {
      status: 200,
      body: {
        products: [
          { id: 1, name: "Widget Pro", price: 49.99, stock: 142 },
          { id: 2, name: "Gadget Ultra", price: 129.99, stock: 28 },
        ],
        total: 2,
      },
      headers: { "Content-Type": "application/json" },
    };
  }
}

// ── Base Decorator — delegates by default ────────────────────────────────────

abstract class RequestHandlerDecorator implements RequestHandler {
  constructor(protected readonly wrapped: RequestHandler) {}

  // Default: pass through — subclasses override to add behavior
  handle(request: HttpRequest): Promise<HttpResponse> {
    return this.wrapped.handle(request);
  }
}

// ── Concrete Decorators ───────────────────────────────────────────────────────

class LoggingDecorator extends RequestHandlerDecorator {
  constructor(wrapped: RequestHandler, private readonly logger = console) {
    super(wrapped);
  }

  async handle(request: HttpRequest): Promise<HttpResponse> {
    const start = Date.now();
    request.startTime = start;

    this.logger.log(`[Logger] --> ${request.method} ${request.path} | headers: ${JSON.stringify(request.headers)}`);

    const response = await this.wrapped.handle(request);

    const duration = Date.now() - start;
    this.logger.log(
      `[Logger] <-- ${request.method} ${request.path} | ${response.status} | ${duration}ms${response.cached ? " (cached)" : ""}`
    );

    return response;
  }
}

class AuthenticationDecorator extends RequestHandlerDecorator {
  private readonly validTokens = new Map<string, string>([
    ["Bearer token_alice_123", "user_alice"],
    ["Bearer token_bob_456", "user_bob"],
    ["Bearer token_admin_789", "user_admin"],
  ]);

  async handle(request: HttpRequest): Promise<HttpResponse> {
    const authHeader = request.headers["authorization"] ?? request.headers["Authorization"];

    if (!authHeader) {
      return { status: 401, body: { error: "Missing Authorization header" }, headers: {} };
    }

    const userId = this.validTokens.get(authHeader);
    if (!userId) {
      return { status: 403, body: { error: "Invalid or expired token" }, headers: {} };
    }

    // Inject user identity into the request so downstream handlers can use it
    request.userId = userId;
    console.log(`[Auth] Authenticated request as ${userId}`);
    return this.wrapped.handle(request);
  }
}

class RateLimitDecorator extends RequestHandlerDecorator {
  private readonly buckets = new Map<string, { count: number; resetAt: number }>();

  constructor(
    wrapped: RequestHandler,
    private readonly maxRequests: number,
    private readonly windowMs: number
  ) {
    super(wrapped);
  }

  async handle(request: HttpRequest): Promise<HttpResponse> {
    // Rate-limit by userId if authenticated, otherwise by IP (header)
    const key = request.userId ?? request.headers["x-forwarded-for"] ?? "anonymous";
    const now = Date.now();

    let bucket = this.buckets.get(key);
    if (!bucket || now > bucket.resetAt) {
      bucket = { count: 0, resetAt: now + this.windowMs };
      this.buckets.set(key, bucket);
    }

    bucket.count++;

    if (bucket.count > this.maxRequests) {
      const retryAfter = Math.ceil((bucket.resetAt - now) / 1000);
      console.log(`[RateLimit] Limit exceeded for ${key} (${bucket.count}/${this.maxRequests})`);
      return {
        status: 429,
        body: { error: "Too Many Requests", retryAfter },
        headers: {
          "Retry-After": String(retryAfter),
          "X-RateLimit-Limit": String(this.maxRequests),
          "X-RateLimit-Remaining": "0",
        },
      };
    }

    console.log(`[RateLimit] ${key}: ${bucket.count}/${this.maxRequests} requests in window`);
    const response = await this.wrapped.handle(request);
    response.headers["X-RateLimit-Remaining"] = String(this.maxRequests - bucket.count);
    return response;
  }
}

class CachingDecorator extends RequestHandlerDecorator {
  private readonly cache = new Map<string, { response: HttpResponse; expiresAt: number }>();

  constructor(wrapped: RequestHandler, private readonly ttlMs: number) {
    super(wrapped);
  }

  private cacheKey(request: HttpRequest): string {
    // Only cache GET requests; cache key includes path + user for per-user caches
    return `${request.method}:${request.path}:${request.userId ?? "anon"}`;
  }

  async handle(request: HttpRequest): Promise<HttpResponse> {
    // Only cache read requests
    if (request.method !== "GET") {
      return this.wrapped.handle(request);
    }

    const key = this.cacheKey(request);
    const cached = this.cache.get(key);

    if (cached && Date.now() < cached.expiresAt) {
      console.log(`[Cache] HIT for ${key}`);
      return { ...cached.response, cached: true };
    }

    console.log(`[Cache] MISS for ${key}`);
    const response = await this.wrapped.handle(request);

    if (response.status === 200) {
      this.cache.set(key, { response, expiresAt: Date.now() + this.ttlMs });
    }

    return response;
  }
}

class ErrorHandlingDecorator extends RequestHandlerDecorator {
  async handle(request: HttpRequest): Promise<HttpResponse> {
    try {
      return await this.wrapped.handle(request);
    } catch (error) {
      const message = error instanceof Error ? error.message : "Internal Server Error";
      console.error(`[ErrorHandler] Unhandled error on ${request.method} ${request.path}:`, message);
      return {
        status: 500,
        body: { error: "Internal Server Error", requestId: `req_${Date.now()}` },
        headers: { "Content-Type": "application/json" },
      };
    }
  }
}

// ── Demo ─────────────────────────────────────────────────────────────────────

async function main() {
  // Build the pipeline: outermost runs first
  // ErrorHandler → Logger → RateLimit → Auth → Cache → Handler
  const handler = new ErrorHandlingDecorator(
    new LoggingDecorator(
      new RateLimitDecorator(
        new AuthenticationDecorator(
          new CachingDecorator(
            new ProductsApiHandler(),
            5_000  // 5-second cache TTL
          )
        ),
        5,        // 5 requests
        10_000    // per 10-second window
      )
    )
  );

  const baseRequest: HttpRequest = {
    method: "GET",
    path: "/api/products",
    headers: { "Authorization": "Bearer token_alice_123", "Accept": "application/json" },
  };

  console.log("=== Request 1: authenticated GET ===");
  const res1 = await handler.handle({ ...baseRequest });
  console.log(`Status: ${res1.status}\n`);

  console.log("=== Request 2: same GET — should hit cache ===");
  const res2 = await handler.handle({ ...baseRequest });
  console.log(`Status: ${res2.status}, Cached: ${res2.cached}\n`);

  console.log("=== Request 3: unauthenticated ===");
  const res3 = await handler.handle({ method: "GET", path: "/api/products", headers: {} });
  console.log(`Status: ${res3.status}, Body: ${JSON.stringify(res3.body)}\n`);

  console.log("=== Requests 4-7: trigger rate limiter ===");
  for (let i = 4; i <= 7; i++) {
    const res = await handler.handle({ ...baseRequest });
    console.log(`Request ${i}: ${res.status}\n`);
  }
}

main().catch(console.error);
