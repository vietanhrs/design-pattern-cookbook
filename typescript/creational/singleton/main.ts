/**
 * Singleton Pattern — Database Connection Pool
 *
 * Problem: A database connection pool must be shared across the entire
 * application. Creating multiple pools wastes resources and leads to
 * inconsistent state.
 *
 * Solution: Guarantee exactly one instance of the pool exists, providing
 * a global access point without polluting global scope.
 */

interface PoolConfig {
  host: string;
  port: number;
  database: string;
  maxConnections: number;
}

interface Connection {
  id: string;
  createdAt: Date;
  inUse: boolean;
}

class DatabaseConnectionPool {
  // The single instance — private so only this class can set it
  private static instance: DatabaseConnectionPool | null = null;

  private config: PoolConfig;
  private connections: Map<string, Connection> = new Map();
  private queryCount = 0;

  // Private constructor prevents external instantiation
  private constructor(config: PoolConfig) {
    this.config = config;
    console.log(`[Pool] Initialized pool for ${config.host}:${config.port}/${config.database}`);
    // Pre-warm the pool with initial connections
    for (let i = 0; i < Math.min(2, config.maxConnections); i++) {
      this.createConnection();
    }
  }

  /**
   * The controlled access point. Uses lazy initialization — the pool is
   * only created on first call. Thread-safety in Node.js is guaranteed by
   * the single-threaded event loop; in multi-threaded runtimes you'd need
   * a lock here.
   */
  static getInstance(config?: PoolConfig): DatabaseConnectionPool {
    if (!DatabaseConnectionPool.instance) {
      if (!config) {
        throw new Error("DatabaseConnectionPool requires config on first initialization");
      }
      DatabaseConnectionPool.instance = new DatabaseConnectionPool(config);
    }
    return DatabaseConnectionPool.instance;
  }

  // Expose a reset for testing purposes — real apps rarely need this
  static resetInstance(): void {
    DatabaseConnectionPool.instance = null;
  }

  private createConnection(): Connection {
    const conn: Connection = {
      id: `conn_${Math.random().toString(36).slice(2, 9)}`,
      createdAt: new Date(),
      inUse: false,
    };
    this.connections.set(conn.id, conn);
    return conn;
  }

  acquire(): Connection {
    // Find a free connection
    for (const conn of this.connections.values()) {
      if (!conn.inUse) {
        conn.inUse = true;
        return conn;
      }
    }
    // Create a new one if under the limit
    if (this.connections.size < this.config.maxConnections) {
      const conn = this.createConnection();
      conn.inUse = true;
      return conn;
    }
    throw new Error("Connection pool exhausted — all connections are in use");
  }

  release(connectionId: string): void {
    const conn = this.connections.get(connectionId);
    if (!conn) throw new Error(`Unknown connection: ${connectionId}`);
    conn.inUse = false;
  }

  async query<T>(sql: string, params: unknown[] = []): Promise<T[]> {
    const conn = this.acquire();
    try {
      this.queryCount++;
      console.log(`[Pool][${conn.id}] Executing: ${sql} | params: ${JSON.stringify(params)}`);
      // Simulate async DB operation
      await new Promise((r) => setTimeout(r, 10));
      return [] as T[];
    } finally {
      this.release(conn.id);
    }
  }

  stats() {
    const inUse = [...this.connections.values()].filter((c) => c.inUse).length;
    return {
      total: this.connections.size,
      inUse,
      idle: this.connections.size - inUse,
      queriesExecuted: this.queryCount,
    };
  }
}

// --- Demo ---

async function main() {
  const config: PoolConfig = {
    host: "db.example.com",
    port: 5432,
    database: "production",
    maxConnections: 5,
  };

  // First call creates the instance
  const pool1 = DatabaseConnectionPool.getInstance(config);

  // Subsequent calls return the same instance regardless of args
  const pool2 = DatabaseConnectionPool.getInstance();
  const pool3 = DatabaseConnectionPool.getInstance();

  console.log("\n[Demo] Same instance?", pool1 === pool2 && pool2 === pool3); // true

  // Simulate concurrent queries from different parts of the app
  await Promise.all([
    pool1.query("SELECT * FROM users WHERE id = $1", [42]),
    pool2.query("INSERT INTO orders (user_id, total) VALUES ($1, $2)", [42, 99.99]),
    pool3.query("UPDATE inventory SET quantity = quantity - 1 WHERE product_id = $1", [7]),
  ]);

  console.log("\n[Pool Stats]", pool1.stats());
}

main().catch(console.error);
