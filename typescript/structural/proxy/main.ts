/**
 * Proxy Pattern — API Gateway with Caching, Auth, and Lazy Loading
 *
 * Problem: Services need to be accessed with additional cross-cutting concerns:
 * (1) Authorization checks before forwarding calls, (2) Response caching to
 * avoid redundant expensive calls, (3) Lazy initialization of heavy clients.
 *
 * Solution: Implement a proxy that conforms to the same interface as the
 * real service. Clients interact with the proxy; the proxy decides when and
 * whether to forward to the real object.
 */

// ── Subject interface ─────────────────────────────────────────────────────────

interface UserService {
  getUser(id: string): Promise<User>;
  listUsers(filter?: UserFilter): Promise<User[]>;
  updateUser(id: string, data: Partial<User>): Promise<User>;
  deleteUser(id: string): Promise<void>;
}

interface User {
  id: string;
  name: string;
  email: string;
  role: "admin" | "editor" | "viewer";
  createdAt: Date;
  sensitiveData?: { ssn: string; creditScore: number };
}

interface UserFilter {
  role?: User["role"];
  search?: string;
}

// ── Real Subject ──────────────────────────────────────────────────────────────

class RealUserService implements UserService {
  private db = new Map<string, User>([
    ["usr_001", { id: "usr_001", name: "Alice Admin", email: "alice@example.com", role: "admin", createdAt: new Date("2023-01-15"), sensitiveData: { ssn: "***-**-1234", creditScore: 780 } }],
    ["usr_002", { id: "usr_002", name: "Bob Editor", email: "bob@example.com", role: "editor", createdAt: new Date("2023-03-22") }],
    ["usr_003", { id: "usr_003", name: "Carol Viewer", email: "carol@example.com", role: "viewer", createdAt: new Date("2023-06-01") }],
  ]);

  // Simulates expensive DB call
  async getUser(id: string): Promise<User> {
    await new Promise((r) => setTimeout(r, 50));
    const user = this.db.get(id);
    if (!user) throw new Error(`User not found: ${id}`);
    console.log(`  [RealService] DB read: getUser(${id})`);
    return { ...user };
  }

  async listUsers(filter?: UserFilter): Promise<User[]> {
    await new Promise((r) => setTimeout(r, 80));
    console.log(`  [RealService] DB read: listUsers(${JSON.stringify(filter)})`);
    let users = [...this.db.values()].map((u) => ({ ...u }));
    if (filter?.role) users = users.filter((u) => u.role === filter.role);
    if (filter?.search) {
      const q = filter.search.toLowerCase();
      users = users.filter((u) => u.name.toLowerCase().includes(q) || u.email.toLowerCase().includes(q));
    }
    return users;
  }

  async updateUser(id: string, data: Partial<User>): Promise<User> {
    await new Promise((r) => setTimeout(r, 60));
    const user = this.db.get(id);
    if (!user) throw new Error(`User not found: ${id}`);
    const updated = { ...user, ...data, id }; // id is immutable
    this.db.set(id, updated);
    console.log(`  [RealService] DB write: updateUser(${id})`);
    return { ...updated };
  }

  async deleteUser(id: string): Promise<void> {
    await new Promise((r) => setTimeout(r, 40));
    if (!this.db.has(id)) throw new Error(`User not found: ${id}`);
    this.db.delete(id);
    console.log(`  [RealService] DB delete: deleteUser(${id})`);
  }
}

// ── Proxy 1: Caching Proxy ────────────────────────────────────────────────────

class CachingUserServiceProxy implements UserService {
  // Lazy initialization: real service created only when first needed
  private realService?: RealUserService;
  private readonly cache = new Map<string, { data: unknown; expiresAt: number }>();
  private cacheHits = 0;
  private cacheMisses = 0;

  private get service(): RealUserService {
    if (!this.realService) {
      console.log("  [Proxy] Lazily initializing RealUserService (heavy client)");
      this.realService = new RealUserService();
    }
    return this.realService;
  }

  private cacheGet<T>(key: string): T | null {
    const entry = this.cache.get(key);
    if (entry && Date.now() < entry.expiresAt) {
      this.cacheHits++;
      return entry.data as T;
    }
    if (entry) this.cache.delete(key); // expired
    this.cacheMisses++;
    return null;
  }

  private cacheSet(key: string, data: unknown, ttlMs = 30_000): void {
    this.cache.set(key, { data, expiresAt: Date.now() + ttlMs });
  }

  async getUser(id: string): Promise<User> {
    const key = `user:${id}`;
    const cached = this.cacheGet<User>(key);
    if (cached) {
      console.log(`  [Cache] HIT: ${key}`);
      return { ...cached };
    }
    console.log(`  [Cache] MISS: ${key}`);
    const user = await this.service.getUser(id);
    this.cacheSet(key, user);
    return user;
  }

  async listUsers(filter?: UserFilter): Promise<User[]> {
    const key = `users:${JSON.stringify(filter ?? {})}`;
    const cached = this.cacheGet<User[]>(key);
    if (cached) {
      console.log(`  [Cache] HIT: ${key}`);
      return cached.map((u) => ({ ...u }));
    }
    console.log(`  [Cache] MISS: ${key}`);
    const users = await this.service.listUsers(filter);
    this.cacheSet(key, users);
    return users;
  }

  async updateUser(id: string, data: Partial<User>): Promise<User> {
    const user = await this.service.updateUser(id, data);
    // Invalidate affected cache entries on write
    this.cache.delete(`user:${id}`);
    for (const key of this.cache.keys()) {
      if (key.startsWith("users:")) this.cache.delete(key);
    }
    console.log(`  [Cache] Invalidated entries for user ${id}`);
    return user;
  }

  async deleteUser(id: string): Promise<void> {
    await this.service.deleteUser(id);
    this.cache.delete(`user:${id}`);
    for (const key of this.cache.keys()) {
      if (key.startsWith("users:")) this.cache.delete(key);
    }
  }

  stats() {
    return {
      cacheHits: this.cacheHits,
      cacheMisses: this.cacheMisses,
      hitRate: this.cacheHits / (this.cacheHits + this.cacheMisses || 1),
      cachedEntries: this.cache.size,
    };
  }
}

// ── Proxy 2: Authorization Proxy (wraps the caching proxy) ───────────────────

interface AuthContext {
  userId: string;
  role: User["role"];
}

class AuthorizingUserServiceProxy implements UserService {
  constructor(
    private readonly inner: UserService,
    private readonly auth: AuthContext
  ) {}

  private assertCan(action: string, condition: boolean): void {
    if (!condition) {
      throw new Error(`[AuthProxy] User ${this.auth.userId} (${this.auth.role}) is not allowed to ${action}`);
    }
  }

  async getUser(id: string): Promise<User> {
    // Viewers can only see themselves; editors and admins can see anyone
    this.assertCan(
      `read user ${id}`,
      this.auth.role !== "viewer" || this.auth.userId === id
    );
    const user = await this.inner.getUser(id);

    // Strip sensitive data for non-admins
    if (this.auth.role !== "admin") {
      delete user.sensitiveData;
    }
    return user;
  }

  async listUsers(filter?: UserFilter): Promise<User[]> {
    // Viewers can only list themselves
    if (this.auth.role === "viewer") {
      const self = await this.inner.getUser(this.auth.userId);
      return [self];
    }
    const users = await this.inner.listUsers(filter);
    // Strip sensitive data for non-admins
    if (this.auth.role !== "admin") {
      users.forEach((u) => delete u.sensitiveData);
    }
    return users;
  }

  async updateUser(id: string, data: Partial<User>): Promise<User> {
    // Only admins can change roles; editors/viewers can only update themselves
    this.assertCan(
      `update user ${id}`,
      this.auth.role === "admin" || (this.auth.userId === id && !data.role)
    );
    return this.inner.updateUser(id, data);
  }

  async deleteUser(id: string): Promise<void> {
    this.assertCan("delete users", this.auth.role === "admin");
    return this.inner.deleteUser(id);
  }
}

// ── Demo ─────────────────────────────────────────────────────────────────────

async function main() {
  // Build a proxy chain: Auth → Cache → Real
  const cachingProxy = new CachingUserServiceProxy();

  const adminService = new AuthorizingUserServiceProxy(cachingProxy, {
    userId: "usr_001",
    role: "admin",
  });

  const viewerService = new AuthorizingUserServiceProxy(cachingProxy, {
    userId: "usr_003",
    role: "viewer",
  });

  console.log("=== Admin: list all users ===");
  const allUsers = await adminService.listUsers();
  console.log(`Got ${allUsers.length} users. sensitiveData present: ${!!allUsers[0].sensitiveData}`);

  console.log("\n=== Admin: get user 1 (cold cache) ===");
  const u1 = await adminService.getUser("usr_001");
  console.log(`${u1.name} | sensitive: ${JSON.stringify(u1.sensitiveData)}`);

  console.log("\n=== Admin: get user 1 again (warm cache) ===");
  const u1Again = await adminService.getUser("usr_001");
  console.log(`${u1Again.name} | from cache`);

  console.log("\n=== Viewer: can only see self ===");
  const viewerList = await viewerService.listUsers();
  console.log(`Viewer sees ${viewerList.length} user(s): ${viewerList.map((u) => u.name).join(", ")}`);

  console.log("\n=== Viewer: try to access another user ===");
  try {
    await viewerService.getUser("usr_001");
  } catch (e) {
    console.log(`Blocked: ${(e as Error).message}`);
  }

  console.log("\n=== Viewer: try to delete ===");
  try {
    await viewerService.deleteUser("usr_002");
  } catch (e) {
    console.log(`Blocked: ${(e as Error).message}`);
  }

  console.log("\n=== Cache stats ===");
  console.log(cachingProxy.stats());
}

main().catch(console.error);
