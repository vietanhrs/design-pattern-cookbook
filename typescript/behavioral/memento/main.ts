/**
 * Memento Pattern — Database Configuration Manager
 *
 * Problem: A production database cluster configuration changes frequently:
 * connection pool sizes, query timeouts, replica hosts, feature flags. When
 * a bad configuration causes instability, the team needs to roll back to a
 * known-good snapshot instantly. Storing the full history externally would
 * expose internal config details to the storage layer.
 *
 * Solution: The DatabaseConfig (Originator) creates Memento snapshots of its
 * internal state. A ConfigHistory (Caretaker) stores snapshots as an opaque
 * stack. The caretaker never reads the snapshot internals — it just holds
 * and returns them. Rolling back asks the Originator to restore from a memento.
 */

// ── Internal state shape — not exported, kept private to Originator ───────────

interface DbConfigState {
  primary: string;
  replicas: string[];
  poolSize: number;
  queryTimeoutMs: number;
  connectionTimeoutMs: number;
  slowQueryThresholdMs: number;
  featureFlags: Record<string, boolean>;
  maxRetries: number;
  ssl: boolean;
}

// ── Memento — opaque snapshot; caretaker can only hold/return it ──────────────

class ConfigMemento {
  // Private constructor forces creation through the Originator only
  private constructor(
    private readonly state: Readonly<DbConfigState>,
    public readonly label: string,
    public readonly createdAt: Date
  ) {}

  // Package-private: only DatabaseConfig can access the state
  static create(state: DbConfigState, label: string): ConfigMemento {
    // Deep-clone to prevent external mutation of the snapshot
    return new ConfigMemento(
      {
        ...state,
        replicas: [...state.replicas],
        featureFlags: { ...state.featureFlags },
      },
      label,
      new Date()
    );
  }

  static restore(memento: ConfigMemento): DbConfigState {
    return {
      ...memento.state,
      replicas: [...memento.state.replicas],
      featureFlags: { ...memento.state.featureFlags },
    };
  }

  toString(): string {
    return `Snapshot("${this.label}" @ ${this.createdAt.toISOString()})`;
  }
}

// ── Originator — DatabaseConfig ───────────────────────────────────────────────

class DatabaseConfig {
  private state: DbConfigState;

  constructor() {
    // Sane production defaults
    this.state = {
      primary:               "db-primary-01.internal:5432",
      replicas:              ["db-replica-01.internal:5432", "db-replica-02.internal:5432"],
      poolSize:              20,
      queryTimeoutMs:        5_000,
      connectionTimeoutMs:   3_000,
      slowQueryThresholdMs:  1_000,
      featureFlags:          { readFromReplica: true, preparedStatements: true },
      maxRetries:            3,
      ssl:                   true,
    };
  }

  // ── Snapshot / restore ────────────────────────────────────────────────────

  snapshot(label: string): ConfigMemento {
    return ConfigMemento.create(this.state, label);
  }

  restore(memento: ConfigMemento): void {
    this.state = ConfigMemento.restore(memento);
    console.log(`[Config] Restored from ${memento}`);
  }

  // ── Mutation methods ──────────────────────────────────────────────────────

  setPrimary(host: string): this {
    this.state.primary = host;
    return this;
  }

  addReplica(host: string): this {
    if (!this.state.replicas.includes(host)) {
      this.state.replicas.push(host);
    }
    return this;
  }

  removeReplica(host: string): this {
    this.state.replicas = this.state.replicas.filter((r) => r !== host);
    return this;
  }

  setPoolSize(size: number): this {
    if (size < 1 || size > 500) throw new RangeError(`Pool size ${size} out of range`);
    this.state.poolSize = size;
    return this;
  }

  setQueryTimeout(ms: number): this {
    this.state.queryTimeoutMs = ms;
    return this;
  }

  setSlowQueryThreshold(ms: number): this {
    this.state.slowQueryThresholdMs = ms;
    return this;
  }

  setFeatureFlag(flag: string, enabled: boolean): this {
    this.state.featureFlags[flag] = enabled;
    return this;
  }

  setMaxRetries(n: number): this {
    this.state.maxRetries = n;
    return this;
  }

  // ── Read accessors ─────────────────────────────────────────────────────────

  get primary(): string { return this.state.primary; }
  get replicas(): readonly string[] { return this.state.replicas; }
  get poolSize(): number { return this.state.poolSize; }
  get queryTimeoutMs(): number { return this.state.queryTimeoutMs; }
  get featureFlags(): Readonly<Record<string, boolean>> { return this.state.featureFlags; }

  print(): void {
    console.log("  Current config:");
    console.log(`    primary:          ${this.state.primary}`);
    console.log(`    replicas:         ${this.state.replicas.join(", ") || "(none)"}`);
    console.log(`    poolSize:         ${this.state.poolSize}`);
    console.log(`    queryTimeout:     ${this.state.queryTimeoutMs}ms`);
    console.log(`    slowQueryThresh:  ${this.state.slowQueryThresholdMs}ms`);
    console.log(`    maxRetries:       ${this.state.maxRetries}`);
    console.log(`    ssl:              ${this.state.ssl}`);
    console.log(`    featureFlags:     ${JSON.stringify(this.state.featureFlags)}`);
  }
}

// ── Caretaker — ConfigHistory ─────────────────────────────────────────────────

class ConfigHistory {
  private readonly snapshots: ConfigMemento[] = [];
  private headIndex = -1;   // points to current position in history (for branching redo)

  constructor(private readonly config: DatabaseConfig) {}

  // Save the current config with a label; truncates any redo-able future
  save(label: string): ConfigMemento {
    // Truncate any future snapshots after current head (branch-on-write)
    this.snapshots.splice(this.headIndex + 1);
    const memento = this.config.snapshot(label);
    this.snapshots.push(memento);
    this.headIndex = this.snapshots.length - 1;
    console.log(`[History] Saved: ${memento}`);
    return memento;
  }

  // Roll back one step
  undo(): boolean {
    if (this.headIndex <= 0) {
      console.log("[History] Nothing to undo");
      return false;
    }
    this.headIndex--;
    const target = this.snapshots[this.headIndex];
    this.config.restore(target);
    return true;
  }

  // Step forward (after undo)
  redo(): boolean {
    if (this.headIndex >= this.snapshots.length - 1) {
      console.log("[History] Nothing to redo");
      return false;
    }
    this.headIndex++;
    const target = this.snapshots[this.headIndex];
    this.config.restore(target);
    return true;
  }

  // Jump to a specific named snapshot
  restoreByLabel(label: string): boolean {
    const index = this.snapshots.findIndex((m) => m.label === label);
    if (index === -1) {
      console.log(`[History] Snapshot "${label}" not found`);
      return false;
    }
    this.headIndex = index;
    this.config.restore(this.snapshots[index]);
    return true;
  }

  listSnapshots(): void {
    console.log("[History] Snapshots:");
    this.snapshots.forEach((m, i) => {
      const marker = i === this.headIndex ? " <-- HEAD" : "";
      console.log(`  [${i}] ${m}${marker}`);
    });
  }
}

// ── Demo ─────────────────────────────────────────────────────────────────────

function main() {
  const config  = new DatabaseConfig();
  const history = new ConfigHistory(config);

  console.log("=== Database Configuration Manager — Memento Pattern ===\n");

  // Save initial baseline
  history.save("baseline-v1");

  console.log("\n--- Step 1: Scale up for traffic spike ---");
  config.setPoolSize(80).setQueryTimeout(3_000);
  history.save("traffic-spike-config");
  config.print();

  console.log("\n--- Step 2: Add a new replica for read scaling ---");
  config.addReplica("db-replica-03.internal:5432");
  config.setFeatureFlag("readFromReplica", true);
  history.save("after-replica-03-added");
  config.print();

  console.log("\n--- Step 3: Promote new primary during failover ---");
  config.setPrimary("db-replica-01.internal:5432");
  config.removeReplica("db-replica-01.internal:5432");
  config.addReplica("db-primary-01.internal:5432");  // old primary becomes replica
  history.save("failover-to-replica-01");
  config.print();

  console.log("\n--- Step 4: Experimental — disable prepared statements ---");
  config.setFeatureFlag("preparedStatements", false);
  config.setMaxRetries(5);
  history.save("experimental-no-prepared-stmts");
  config.print();

  console.log("\n--- Incident: latency spike detected — rolling back one step ---");
  history.undo();
  config.print();

  console.log("\n--- Still bad — rolling back to replica-03 baseline ---");
  history.restoreByLabel("after-replica-03-added");
  config.print();

  console.log("\n--- All snapshots ---");
  history.listSnapshots();

  console.log("\n--- Step 5: Re-apply scale-up from a different baseline ---");
  config.setPoolSize(100);  // new change on top of older snapshot
  history.save("scaled-up-from-replica-baseline");

  console.log("\n--- Undo the new scale-up ---");
  history.undo();
  config.print();

  console.log("\n--- Redo the scale-up ---");
  history.redo();
  config.print();

  console.log("\n--- Final snapshot list ---");
  history.listSnapshots();
}

main();
