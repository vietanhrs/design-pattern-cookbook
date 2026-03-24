/**
 * Chain of Responsibility Pattern — HTTP Middleware Pipeline
 *
 * Problem: An HTTP server needs to process requests through a series of
 * concerns: request parsing, authentication, authorization, rate limiting,
 * input validation, and finally the business logic handler. Any step may
 * terminate the chain early (e.g., 401 on failed auth).
 *
 * Solution: Each middleware is a handler that either handles the request
 * itself or passes it to the next handler in the chain. Handlers are
 * independent, reusable, and composable.
 */

// ── Request / Response types ──────────────────────────────────────────────────

interface Request {
  method: string;
  path: string;
  headers: Record<string, string>;
  body?: unknown;
  // Metadata populated by middleware
  userId?: string;
  userRole?: string;
  parsedBody?: Record<string, unknown>;
}

interface Response {
  status: number;
  body: unknown;
  headers: Record<string, string>;
}

function jsonResponse(status: number, body: unknown): Response {
  return { status, body, headers: { "Content-Type": "application/json" } };
}

// ── Handler interface ─────────────────────────────────────────────────────────

abstract class Middleware {
  protected next: Middleware | null = null;

  setNext(handler: Middleware): Middleware {
    this.next = handler;
    // Return the next handler so we can chain: a.setNext(b).setNext(c)
    return handler;
  }

  protected passToNext(request: Request): Promise<Response> {
    if (this.next) {
      return this.next.handle(request);
    }
    // End of chain with no handler — 404
    return Promise.resolve(jsonResponse(404, { error: "Not Found" }));
  }

  abstract handle(request: Request): Promise<Response>;
}

// ── Concrete Handlers ─────────────────────────────────────────────────────────

class RequestLoggerMiddleware extends Middleware {
  async handle(request: Request): Promise<Response> {
    const start = Date.now();
    console.log(`[Logger] --> ${request.method} ${request.path}`);

    const response = await this.passToNext(request);

    const duration = Date.now() - start;
    console.log(`[Logger] <-- ${request.method} ${request.path} ${response.status} (${duration}ms)`);
    return response;
  }
}

class JsonBodyParserMiddleware extends Middleware {
  async handle(request: Request): Promise<Response> {
    if (request.body && typeof request.body === "string") {
      try {
        request.parsedBody = JSON.parse(request.body) as Record<string, unknown>;
        console.log(`  [Parser] Parsed JSON body with ${Object.keys(request.parsedBody).length} keys`);
      } catch {
        return jsonResponse(400, { error: "Invalid JSON body" });
      }
    } else if (request.body && typeof request.body === "object") {
      request.parsedBody = request.body as Record<string, unknown>;
    }
    return this.passToNext(request);
  }
}

class AuthenticationMiddleware extends Middleware {
  // In real code: verify JWT, check session, etc.
  private readonly tokens = new Map<string, { userId: string; role: string }>([
    ["Bearer admin-token-xyz", { userId: "usr_admin", role: "admin" }],
    ["Bearer user-token-abc",  { userId: "usr_001",   role: "user" }],
    ["Bearer readonly-token",  { userId: "usr_002",   role: "viewer" }],
  ]);

  // Public routes that don't require authentication
  private readonly publicRoutes = ["/health", "/login", "/register"];

  async handle(request: Request): Promise<Response> {
    if (this.publicRoutes.includes(request.path)) {
      return this.passToNext(request);
    }

    const authHeader = request.headers["authorization"] ?? request.headers["Authorization"];
    if (!authHeader) {
      console.log("  [Auth] Missing Authorization header");
      return jsonResponse(401, { error: "Authentication required" });
    }

    const identity = this.tokens.get(authHeader);
    if (!identity) {
      console.log("  [Auth] Invalid token");
      return jsonResponse(401, { error: "Invalid or expired token" });
    }

    // Mutate request to inject identity for downstream handlers
    request.userId = identity.userId;
    request.userRole = identity.role;
    console.log(`  [Auth] Authenticated: ${identity.userId} (${identity.role})`);
    return this.passToNext(request);
  }
}

class AuthorizationMiddleware extends Middleware {
  // Route-level permission rules
  private readonly rules: Array<{
    method: string;
    pathPattern: RegExp;
    allowedRoles: string[];
  }> = [
    { method: "DELETE", pathPattern: /^\/users\//, allowedRoles: ["admin"] },
    { method: "POST",   pathPattern: /^\/admin\//,  allowedRoles: ["admin"] },
    { method: "GET",    pathPattern: /^\/reports\//, allowedRoles: ["admin", "user"] },
    { method: "GET",    pathPattern: /^\//,          allowedRoles: ["admin", "user", "viewer"] },
    { method: "POST",   pathPattern: /^\//,          allowedRoles: ["admin", "user"] },
  ];

  async handle(request: Request): Promise<Response> {
    if (!request.userRole) {
      // Authentication middleware should have set this — defensive check
      return this.passToNext(request);
    }

    const matchingRule = this.rules.find(
      (r) => r.method === request.method && r.pathPattern.test(request.path)
    );

    if (matchingRule && !matchingRule.allowedRoles.includes(request.userRole)) {
      console.log(`  [Authz] Denied: ${request.userRole} cannot ${request.method} ${request.path}`);
      return jsonResponse(403, { error: "Insufficient permissions" });
    }

    return this.passToNext(request);
  }
}

class RateLimiterMiddleware extends Middleware {
  private readonly counters = new Map<string, { count: number; resetAt: number }>();

  constructor(
    private readonly maxRpm: number // max requests per minute
  ) {
    super();
  }

  async handle(request: Request): Promise<Response> {
    const key = request.userId ?? request.headers["x-forwarded-for"] ?? "anon";
    const now = Date.now();
    let bucket = this.counters.get(key);

    if (!bucket || now > bucket.resetAt) {
      bucket = { count: 0, resetAt: now + 60_000 };
      this.counters.set(key, bucket);
    }

    bucket.count++;

    if (bucket.count > this.maxRpm) {
      const retryAfter = Math.ceil((bucket.resetAt - now) / 1000);
      console.log(`  [RateLimit] Exceeded for ${key}: ${bucket.count}/${this.maxRpm}`);
      return jsonResponse(429, { error: "Too Many Requests", retryAfter });
    }

    console.log(`  [RateLimit] ${key}: ${bucket.count}/${this.maxRpm}`);
    return this.passToNext(request);
  }
}

class ValidationMiddleware extends Middleware {
  private readonly schemas: Map<string, (body: Record<string, unknown>) => string[]>;

  constructor() {
    super();
    // Simple validation schemas: return list of error messages
    this.schemas = new Map([
      ["POST:/users", (b) => {
        const errors: string[] = [];
        if (!b.name || typeof b.name !== "string") errors.push("name is required");
        if (!b.email || !/^[^@]+@[^@]+$/.test(String(b.email))) errors.push("valid email required");
        if (!b.password || String(b.password).length < 8) errors.push("password must be 8+ chars");
        return errors;
      }],
    ]);
  }

  async handle(request: Request): Promise<Response> {
    const schemaKey = `${request.method}:${request.path}`;
    const validator = this.schemas.get(schemaKey);

    if (validator && request.parsedBody) {
      const errors = validator(request.parsedBody);
      if (errors.length > 0) {
        console.log(`  [Validation] Failed: ${errors.join(", ")}`);
        return jsonResponse(422, { error: "Validation failed", details: errors });
      }
      console.log("  [Validation] Passed");
    }

    return this.passToNext(request);
  }
}

// ── Final Handler (business logic) ────────────────────────────────────────────

class UsersRouteHandler extends Middleware {
  async handle(request: Request): Promise<Response> {
    if (request.path === "/users" && request.method === "GET") {
      return jsonResponse(200, {
        users: [
          { id: "usr_001", name: "Alice", role: "admin" },
          { id: "usr_002", name: "Bob", role: "user" },
        ],
        requestedBy: request.userId,
      });
    }

    if (request.path === "/users" && request.method === "POST") {
      const body = request.parsedBody ?? {};
      return jsonResponse(201, {
        id: `usr_${Math.random().toString(36).slice(2, 7)}`,
        ...body,
        createdBy: request.userId,
      });
    }

    if (request.path.startsWith("/users/") && request.method === "DELETE") {
      const id = request.path.split("/")[2];
      return jsonResponse(200, { deleted: id, by: request.userId });
    }

    return jsonResponse(404, { error: "Route not found" });
  }
}

// ── Chain builder utility ─────────────────────────────────────────────────────

function buildChain(...handlers: Middleware[]): Middleware {
  for (let i = 0; i < handlers.length - 1; i++) {
    handlers[i].setNext(handlers[i + 1]);
  }
  return handlers[0];
}

// ── Demo ─────────────────────────────────────────────────────────────────────

async function main() {
  const pipeline = buildChain(
    new RequestLoggerMiddleware(),
    new JsonBodyParserMiddleware(),
    new AuthenticationMiddleware(),
    new AuthorizationMiddleware(),
    new RateLimiterMiddleware(100),
    new ValidationMiddleware(),
    new UsersRouteHandler()
  );

  const scenarios: Array<[string, Request]> = [
    ["Authenticated GET users", {
      method: "GET", path: "/users",
      headers: { Authorization: "Bearer user-token-abc" },
    }],
    ["Unauthenticated request", {
      method: "GET", path: "/users",
      headers: {},
    }],
    ["Viewer tries DELETE (forbidden)", {
      method: "DELETE", path: "/users/usr_001",
      headers: { Authorization: "Bearer readonly-token" },
    }],
    ["Admin DELETE", {
      method: "DELETE", path: "/users/usr_001",
      headers: { Authorization: "Bearer admin-token-xyz" },
    }],
    ["POST with valid body", {
      method: "POST", path: "/users",
      headers: { Authorization: "Bearer admin-token-xyz", "Content-Type": "application/json" },
      body: JSON.stringify({ name: "Dave", email: "dave@example.com", password: "securepass" }),
    }],
    ["POST with invalid body", {
      method: "POST", path: "/users",
      headers: { Authorization: "Bearer admin-token-xyz" },
      body: JSON.stringify({ name: "", email: "not-an-email" }),
    }],
  ];

  for (const [label, request] of scenarios) {
    console.log(`\n${"─".repeat(50)}`);
    console.log(`Scenario: ${label}`);
    const response = await pipeline.handle(request);
    console.log(`Result: ${response.status} — ${JSON.stringify(response.body)}`);
  }
}

main().catch(console.error);
