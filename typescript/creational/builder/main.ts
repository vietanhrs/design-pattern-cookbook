/**
 * Builder Pattern — HTTP Request Builder
 *
 * Problem: Constructing complex HTTP requests requires many optional
 * parameters (headers, query params, body, auth, retry config, timeout).
 * Telescoping constructors become unreadable, and plain objects offer
 * no type safety or validation at construction time.
 *
 * Solution: Separate construction from representation. A fluent builder
 * lets callers set only what they need, validates at build time, and
 * returns an immutable request object.
 */

type HttpMethod = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
type ContentType = "application/json" | "application/x-www-form-urlencoded" | "multipart/form-data" | "text/plain";

interface RetryConfig {
  maxAttempts: number;
  backoffMs: number;
  retryOn: number[];  // HTTP status codes that trigger a retry
}

interface AuthConfig {
  type: "bearer" | "basic" | "api-key";
  token?: string;
  username?: string;
  password?: string;
  headerName?: string;
}

// The product — immutable once built
interface HttpRequest {
  readonly method: HttpMethod;
  readonly url: string;
  readonly headers: Readonly<Record<string, string>>;
  readonly queryParams: Readonly<Record<string, string>>;
  readonly body?: unknown;
  readonly timeout: number;
  readonly retry?: RetryConfig;
  readonly auth?: AuthConfig;
  toString(): string;
}

// ── Builder ──────────────────────────────────────────────────────────────────

class HttpRequestBuilder {
  private method: HttpMethod = "GET";
  private url = "";
  private headers: Record<string, string> = {};
  private queryParams: Record<string, string> = {};
  private body?: unknown;
  private timeout = 30_000;
  private retry?: RetryConfig;
  private auth?: AuthConfig;

  // Fluent setters — each returns `this` for chaining
  withMethod(method: HttpMethod): this {
    this.method = method;
    return this;
  }

  withUrl(url: string): this {
    this.url = url;
    return this;
  }

  withHeader(name: string, value: string): this {
    this.headers[name] = value;
    return this;
  }

  withHeaders(headers: Record<string, string>): this {
    Object.assign(this.headers, headers);
    return this;
  }

  withQueryParam(name: string, value: string | number | boolean): this {
    this.queryParams[name] = String(value);
    return this;
  }

  withBody(body: unknown, contentType: ContentType = "application/json"): this {
    this.body = body;
    this.headers["Content-Type"] = contentType;
    return this;
  }

  withTimeout(ms: number): this {
    if (ms <= 0) throw new Error("Timeout must be positive");
    this.timeout = ms;
    return this;
  }

  withBearerToken(token: string): this {
    this.auth = { type: "bearer", token };
    this.headers["Authorization"] = `Bearer ${token}`;
    return this;
  }

  withBasicAuth(username: string, password: string): this {
    this.auth = { type: "basic", username, password };
    const encoded = Buffer.from(`${username}:${password}`).toString("base64");
    this.headers["Authorization"] = `Basic ${encoded}`;
    return this;
  }

  withApiKey(headerName: string, key: string): this {
    this.auth = { type: "api-key", headerName, token: key };
    this.headers[headerName] = key;
    return this;
  }

  withRetry(config: Partial<RetryConfig> = {}): this {
    this.retry = {
      maxAttempts: config.maxAttempts ?? 3,
      backoffMs: config.backoffMs ?? 1000,
      retryOn: config.retryOn ?? [429, 500, 502, 503, 504],
    };
    return this;
  }

  withJsonAccept(): this {
    this.headers["Accept"] = "application/json";
    return this;
  }

  // The build method validates and returns the immutable product
  build(): HttpRequest {
    if (!this.url) {
      throw new Error("URL is required");
    }

    const url = new URL(this.url);
    for (const [key, value] of Object.entries(this.queryParams)) {
      url.searchParams.set(key, value);
    }

    if (["GET", "DELETE"].includes(this.method) && this.body !== undefined) {
      console.warn(`[HttpRequest] Warning: ${this.method} requests should not have a body`);
    }

    // Freeze copies of mutable state so the product is truly immutable
    const frozenHeaders = Object.freeze({ ...this.headers });
    const frozenParams = Object.freeze({ ...this.queryParams });
    const frozenBody = this.body;
    const method = this.method;
    const timeout = this.timeout;
    const retry = this.retry ? Object.freeze({ ...this.retry }) : undefined;
    const auth = this.auth ? Object.freeze({ ...this.auth }) : undefined;
    const fullUrl = url.toString();

    return {
      method,
      url: fullUrl,
      headers: frozenHeaders,
      queryParams: frozenParams,
      body: frozenBody,
      timeout,
      retry,
      auth,
      toString() {
        const bodyStr = frozenBody ? `\nBody: ${JSON.stringify(frozenBody, null, 2)}` : "";
        const headersStr = Object.entries(frozenHeaders)
          .map(([k, v]) => `  ${k}: ${v}`)
          .join("\n");
        return `${method} ${fullUrl}\nHeaders:\n${headersStr}${bodyStr}`;
      },
    };
  }
}

// ── Director — encapsulates common request construction recipes ───────────────

class ApiRequestDirector {
  constructor(
    private readonly baseUrl: string,
    private readonly apiKey: string
  ) {}

  // Pre-configured builders for common patterns
  authorizedGet(path: string): HttpRequestBuilder {
    return new HttpRequestBuilder()
      .withMethod("GET")
      .withUrl(`${this.baseUrl}${path}`)
      .withApiKey("X-API-Key", this.apiKey)
      .withJsonAccept()
      .withTimeout(10_000)
      .withRetry();
  }

  authorizedPost(path: string, body: unknown): HttpRequestBuilder {
    return new HttpRequestBuilder()
      .withMethod("POST")
      .withUrl(`${this.baseUrl}${path}`)
      .withApiKey("X-API-Key", this.apiKey)
      .withBody(body)
      .withJsonAccept()
      .withTimeout(30_000)
      .withRetry({ maxAttempts: 2 });
  }
}

// ── Demo ─────────────────────────────────────────────────────────────────────

function main() {
  // 1. Simple GET with query params
  const searchRequest = new HttpRequestBuilder()
    .withMethod("GET")
    .withUrl("https://api.example.com/products")
    .withQueryParam("category", "electronics")
    .withQueryParam("page", 1)
    .withQueryParam("limit", 20)
    .withBearerToken("eyJhbGciOiJIUzI1NiJ9.token")
    .withJsonAccept()
    .withTimeout(5_000)
    .withRetry({ maxAttempts: 3, retryOn: [429, 503] })
    .build();

  console.log("=== Search Request ===");
  console.log(searchRequest.toString());

  // 2. POST with JSON body
  const createOrderRequest = new HttpRequestBuilder()
    .withMethod("POST")
    .withUrl("https://api.example.com/orders")
    .withBearerToken("eyJhbGciOiJIUzI1NiJ9.token")
    .withBody({
      customerId: "cust_123",
      items: [{ productId: "prod_456", quantity: 2, price: 29.99 }],
      shippingAddress: { street: "123 Main St", city: "Portland", zip: "97201" },
    })
    .withHeader("X-Idempotency-Key", "order-2024-001")
    .withTimeout(15_000)
    .build();

  console.log("\n=== Create Order Request ===");
  console.log(createOrderRequest.toString());

  // 3. Director pattern — standardized API calls
  const director = new ApiRequestDirector("https://internal.api.corp/v2", "sk-prod-abc123");

  const listUsersRequest = director.authorizedGet("/users")
    .withQueryParam("role", "admin")
    .withQueryParam("active", true)
    .build();

  console.log("\n=== List Users (via Director) ===");
  console.log(listUsersRequest.toString());
  console.log(`\nRetry config: ${JSON.stringify(listUsersRequest.retry)}`);
  console.log(`Timeout: ${listUsersRequest.timeout}ms`);
}

main();
