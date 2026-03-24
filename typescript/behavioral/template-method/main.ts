/**
 * Template Method Pattern — Multi-Source Data Import Pipeline
 *
 * Problem: An analytics platform imports data from three sources: CSV files,
 * REST APIs (JSON), and a PostgreSQL database. Every import follows the same
 * lifecycle: connect → fetch → validate → transform → load → summarize →
 * disconnect. The high-level algorithm is fixed; only the source-specific
 * mechanics vary. Duplicating the pipeline skeleton in three classes leads to
 * drift — if retry logic improves in the CSV importer, the others don't get it.
 *
 * Solution: An abstract DataImporter defines run() as the template method with
 * the invariant steps. Source-specific abstract methods (connect, fetch,
 * transform, disconnect) are implemented by subclasses. Hook methods with
 * default no-op implementations let subclasses optionally extend behaviour
 * (e.g. only the API importer needs rate-limit handling).
 */

// ── Domain types ──────────────────────────────────────────────────────────────

interface ImportRecord {
  id: string;
  [key: string]: unknown;
}

interface ValidationError {
  rowIndex: number;
  field: string;
  message: string;
}

interface ImportSummary {
  source: string;
  fetchedCount: number;
  validCount: number;
  loadedCount: number;
  skippedCount: number;
  errors: ValidationError[];
  durationMs: number;
}

// ── Abstract template ─────────────────────────────────────────────────────────

abstract class DataImporter<TRaw = unknown> {
  protected validationErrors: ValidationError[] = [];
  protected fetchedRows: TRaw[] = [];

  // ── Template method — defines the invariant algorithm ──────────────────────
  async run(): Promise<ImportSummary> {
    const start = Date.now();
    this.validationErrors = [];

    console.log(`\n[${this.sourceName}] Starting import...`);

    await this.connect();
    await this.beforeFetch();                         // hook

    console.log(`[${this.sourceName}] Fetching data...`);
    this.fetchedRows = await this.fetch();
    console.log(`[${this.sourceName}] Fetched ${this.fetchedRows.length} raw records`);

    await this.afterFetch(this.fetchedRows);          // hook

    console.log(`[${this.sourceName}] Validating...`);
    const validRaw = this.validate(this.fetchedRows);

    console.log(`[${this.sourceName}] Transforming ${validRaw.length} valid records...`);
    const records = validRaw.map((row, i) => this.transform(row, i));

    console.log(`[${this.sourceName}] Loading ${records.length} records...`);
    const loadedCount = await this.load(records);

    await this.afterLoad(records);                    // hook

    await this.disconnect();

    const summary: ImportSummary = {
      source: this.sourceName,
      fetchedCount: this.fetchedRows.length,
      validCount: validRaw.length,
      loadedCount,
      skippedCount: this.fetchedRows.length - validRaw.length,
      errors: this.validationErrors,
      durationMs: Date.now() - start,
    };

    this.printSummary(summary);
    return summary;
  }

  // ── Abstract steps — subclasses must implement ────────────────────────────

  protected abstract get sourceName(): string;
  protected abstract connect(): Promise<void>;
  protected abstract fetch(): Promise<TRaw[]>;
  protected abstract transform(raw: TRaw, index: number): ImportRecord;
  protected abstract disconnect(): Promise<void>;

  // ── Concrete step — shared validation logic ────────────────────────────────

  protected validate(rows: TRaw[]): TRaw[] {
    const valid: TRaw[] = [];
    rows.forEach((row, i) => {
      const errors = this.validateRow(row, i);
      if (errors.length === 0) {
        valid.push(row);
      } else {
        this.validationErrors.push(...errors);
      }
    });
    return valid;
  }

  // Override in subclasses to add source-specific validation rules
  protected validateRow(_row: TRaw, _index: number): ValidationError[] {
    return [];
  }

  // ── Concrete step — shared load logic ─────────────────────────────────────

  protected async load(records: ImportRecord[]): Promise<number> {
    // Shared bulk-upsert logic with conflict resolution
    let loaded = 0;
    for (const record of records) {
      // Simulate upsert — in production: INSERT ... ON CONFLICT DO UPDATE
      console.log(`  [Load] Upsert id=${record.id}`);
      loaded++;
    }
    return loaded;
  }

  // ── Hook methods — optional override, no-op defaults ─────────────────────

  protected async beforeFetch(): Promise<void> {}
  protected async afterFetch(_rawRows: TRaw[]): Promise<void> {}
  protected async afterLoad(_records: ImportRecord[]): Promise<void> {}

  // ── Invariant helper ───────────────────────────────────────────────────────

  private printSummary(s: ImportSummary): void {
    console.log(`[${s.source}] Import complete in ${s.durationMs}ms`);
    console.log(`  fetched=${s.fetchedCount}  valid=${s.validCount}  loaded=${s.loadedCount}  skipped=${s.skippedCount}`);
    if (s.errors.length > 0) {
      console.log(`  ${s.errors.length} validation error(s):`);
      s.errors.slice(0, 3).forEach((e) => console.log(`    row ${e.rowIndex}: ${e.field} — ${e.message}`));
      if (s.errors.length > 3) console.log(`    ... and ${s.errors.length - 3} more`);
    }
  }
}

// ── Concrete Importer 1 — CSV File ────────────────────────────────────────────

interface CsvRow {
  line: number;
  fields: string[];
  raw: string;
}

class CsvFileImporter extends DataImporter<CsvRow> {
  protected get sourceName() { return "CSV File"; }

  constructor(
    private readonly filePath: string,
    private readonly columns: string[],
    private readonly delimiter = ","
  ) {
    super();
  }

  protected async connect(): Promise<void> {
    console.log(`[CSV] Opening file: ${this.filePath}`);
    // In production: open file stream
  }

  protected async fetch(): Promise<CsvRow[]> {
    // Simulated CSV content
    const simulatedContent = [
      "user_id,first_name,last_name,email,signup_date",
      "101,Alice,Smith,alice@example.com,2024-01-15",
      "102,Bob,Jones,bob@example.com,2024-01-20",
      "103,,Broken,,bad-date",          // invalid — missing first_name, email, bad date
      "104,Carol,Wu,carol@example.com,2024-02-01",
      "105,Dave,Kim,dave@example.com,2024-02-10",
    ];

    return simulatedContent.slice(1).map((line, i) => ({
      line: i + 2,
      fields: line.split(this.delimiter),
      raw: line,
    }));
  }

  protected validateRow(row: CsvRow, index: number): ValidationError[] {
    const errors: ValidationError[] = [];
    const [, firstName, , email, date] = row.fields;

    if (!firstName?.trim()) errors.push({ rowIndex: row.line, field: "first_name", message: "Required" });
    if (!email?.includes("@")) errors.push({ rowIndex: row.line, field: "email", message: "Invalid email" });
    if (!date?.match(/^\d{4}-\d{2}-\d{2}$/)) errors.push({ rowIndex: row.line, field: "signup_date", message: "Invalid date format (YYYY-MM-DD)" });

    return errors;
  }

  protected transform(row: CsvRow, index: number): ImportRecord {
    const [userId, firstName, lastName, email, signupDate] = row.fields;
    return {
      id: `user_${userId}`,
      firstName: firstName.trim(),
      lastName: lastName.trim(),
      email: email.trim().toLowerCase(),
      signupDate,
      source: "csv",
      importedAt: new Date().toISOString(),
    };
  }

  protected async disconnect(): Promise<void> {
    console.log("[CSV] Closing file handle");
  }

  // Hook — log file stats after fetching
  protected async afterFetch(rows: CsvRow[]): Promise<void> {
    const bytes = rows.reduce((s, r) => s + r.raw.length, 0);
    console.log(`[CSV] Read ${bytes} bytes, ${rows.length} data rows`);
  }
}

// ── Concrete Importer 2 — REST API (JSON) ─────────────────────────────────────

interface ApiProduct {
  productId: number;
  title: string;
  price: number;
  category: string;
  stock: number;
  sku?: string;
}

class RestApiImporter extends DataImporter<ApiProduct> {
  protected get sourceName() { return "REST API"; }

  private requestCount = 0;
  private readonly pageSize = 2;   // small pages for demo

  constructor(
    private readonly baseUrl: string,
    private readonly apiKey: string
  ) {
    super();
  }

  protected async connect(): Promise<void> {
    console.log(`[API] Authenticating with ${this.baseUrl}`);
    // In production: validate API key, get OAuth token, etc.
  }

  // Hook — throttle before each page fetch
  protected async beforeFetch(): Promise<void> {
    console.log(`[API] Rate limit: 100 req/min — current request budget available`);
  }

  protected async fetch(): Promise<ApiProduct[]> {
    // Simulate paginated API responses
    const allProducts: ApiProduct[] = [];
    const pages = [
      [
        { productId: 1, title: "Mechanical Keyboard",  price: 129.99, category: "peripherals", stock: 45 },
        { productId: 2, title: "USB-C Hub",            price:  49.99, category: "accessories", stock: 120, sku: "HUB-7PORT" },
      ],
      [
        { productId: 3, title: "",                     price:   0,    category: "",            stock: -1 },  // invalid
        { productId: 4, title: "Webcam HD",            price:  89.99, category: "peripherals", stock: 33, sku: "CAM-1080" },
      ],
      [
        { productId: 5, title: "Laptop Stand",         price:  34.99, category: "accessories", stock: 75 },
      ],
    ];

    for (let page = 0; page < pages.length; page++) {
      this.requestCount++;
      console.log(`  [API] GET ${this.baseUrl}/products?page=${page + 1}&pageSize=${this.pageSize}`);
      allProducts.push(...pages[page]);
    }

    return allProducts;
  }

  protected validateRow(row: ApiProduct, index: number): ValidationError[] {
    const errors: ValidationError[] = [];
    if (!row.title?.trim()) errors.push({ rowIndex: index, field: "title", message: "Product title is required" });
    if (row.price <= 0)     errors.push({ rowIndex: index, field: "price", message: "Price must be positive" });
    if (row.stock < 0)      errors.push({ rowIndex: index, field: "stock", message: "Stock cannot be negative" });
    if (!row.category)      errors.push({ rowIndex: index, field: "category", message: "Category is required" });
    return errors;
  }

  protected transform(raw: ApiProduct): ImportRecord {
    return {
      id: `prod_${raw.productId}`,
      title: raw.title.trim(),
      price: raw.price,
      category: raw.category.toLowerCase(),
      stock: raw.stock,
      sku: raw.sku ?? `AUTO-${raw.productId}`,
      source: "api",
      importedAt: new Date().toISOString(),
    };
  }

  protected async disconnect(): Promise<void> {
    console.log(`[API] Session closed — made ${this.requestCount} request(s)`);
  }

  // Hook — send import report back to API
  protected async afterLoad(records: ImportRecord[]): Promise<void> {
    console.log(`[API] Sending import acknowledgement: ${records.length} products synced`);
  }
}

// ── Concrete Importer 3 — Database Query ──────────────────────────────────────

interface DbOrderRow {
  order_id: string;
  customer_id: string;
  total_amount: string;   // NUMERIC from DB comes as string
  status: string;
  created_at: string;
  item_count: number;
}

class DatabaseImporter extends DataImporter<DbOrderRow> {
  protected get sourceName() { return "PostgreSQL"; }

  private connectionOpen = false;

  constructor(
    private readonly connectionString: string,
    private readonly query: string
  ) {
    super();
  }

  protected async connect(): Promise<void> {
    console.log(`[PG] Connecting to ${this.connectionString.replace(/:[^:@]+@/, ":***@")}`);
    // In production: pg.Pool.connect()
    this.connectionOpen = true;
    console.log(`[PG] Connection established — server version 16.1`);
  }

  protected async fetch(): Promise<DbOrderRow[]> {
    console.log(`[PG] Executing query: ${this.query}`);
    // Simulated query results
    return [
      { order_id: "ORD-001", customer_id: "C1", total_amount: "149.99", status: "shipped",   created_at: "2024-01-10", item_count: 2 },
      { order_id: "ORD-002", customer_id: "C2", total_amount: "89.50",  status: "delivered", created_at: "2024-01-11", item_count: 1 },
      { order_id: "ORD-003", customer_id: "",   total_amount: "0",      status: "unknown",   created_at: "",           item_count: 0 },
      { order_id: "ORD-004", customer_id: "C3", total_amount: "312.00", status: "processing",created_at: "2024-01-12", item_count: 5 },
    ];
  }

  protected validateRow(row: DbOrderRow, index: number): ValidationError[] {
    const errors: ValidationError[] = [];
    const validStatuses = ["draft", "confirmed", "processing", "shipped", "delivered", "cancelled"];

    if (!row.customer_id)                    errors.push({ rowIndex: index, field: "customer_id", message: "Required" });
    if (parseFloat(row.total_amount) <= 0)   errors.push({ rowIndex: index, field: "total_amount", message: "Must be positive" });
    if (!validStatuses.includes(row.status)) errors.push({ rowIndex: index, field: "status", message: `Invalid status: ${row.status}` });
    if (!row.created_at)                     errors.push({ rowIndex: index, field: "created_at", message: "Required" });

    return errors;
  }

  protected transform(raw: DbOrderRow): ImportRecord {
    return {
      id: raw.order_id,
      customerId: raw.customer_id,
      totalAmount: parseFloat(raw.total_amount),
      status: raw.status,
      createdAt: raw.created_at,
      itemCount: raw.item_count,
      source: "postgres",
      importedAt: new Date().toISOString(),
    };
  }

  protected async disconnect(): Promise<void> {
    if (this.connectionOpen) {
      console.log("[PG] Releasing connection back to pool");
      this.connectionOpen = false;
    }
  }

  // Hook — update a watermark table so the next import is incremental
  protected async afterLoad(records: ImportRecord[]): Promise<void> {
    const latest = records.map((r) => String(r.createdAt)).sort().pop();
    if (latest) {
      console.log(`[PG] Updated import watermark to: ${latest}`);
    }
  }
}

// ── Demo ─────────────────────────────────────────────────────────────────────

async function main() {
  console.log("=== Multi-Source Data Import Pipeline — Template Method Pattern ===");

  const importers = [
    new CsvFileImporter("/data/users_export_2024.csv", ["user_id", "first_name", "last_name", "email", "signup_date"]),
    new RestApiImporter("https://inventory.internal/v2", "sk-prod-abc123xyz"),
    new DatabaseImporter(
      "postgresql://etl_user:secret@db-01.prod:5432/analytics",
      "SELECT * FROM orders WHERE created_at > $1 ORDER BY created_at"
    ),
  ];

  const summaries: ImportSummary[] = [];
  for (const importer of importers) {
    const summary = await importer.run();
    summaries.push(summary);
  }

  // Aggregate report
  console.log("\n=== Pipeline Summary ===");
  console.log("Source".padEnd(15) + "Fetched".padEnd(10) + "Loaded".padEnd(10) + "Skipped".padEnd(10) + "Errors".padEnd(8) + "Time");
  console.log("─".repeat(65));
  let totalFetched = 0, totalLoaded = 0;
  for (const s of summaries) {
    totalFetched += s.fetchedCount;
    totalLoaded  += s.loadedCount;
    console.log(
      s.source.padEnd(15) +
      String(s.fetchedCount).padEnd(10) +
      String(s.loadedCount).padEnd(10) +
      String(s.skippedCount).padEnd(10) +
      String(s.errors.length).padEnd(8) +
      `${s.durationMs}ms`
    );
  }
  console.log("─".repeat(65));
  console.log(`${"TOTAL".padEnd(15)}${String(totalFetched).padEnd(10)}${String(totalLoaded).padEnd(10)}`);
}

main().catch(console.error);
