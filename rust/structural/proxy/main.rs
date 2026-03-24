// Proxy Pattern — Database Query Cache + Access Control
//
// Problem: A reporting service queries a database frequently. Many queries
// are expensive and repeated. Additionally, some tables are restricted to
// admin users only.
//
// We layer two proxies:
//   CachingProxy  — returns cached results to avoid repeated DB hits
//   AccessControlProxy — checks user roles before forwarding queries
//
// Rust angle: Both proxies implement the same trait as the real DB,
// and each holds a Box<dyn Database> to the next layer. This forms a
// decorator chain, similar to the Decorator pattern — but semantically
// Proxy controls access/enhancement, not behavior extension.

use std::collections::HashMap;
use std::time::{Duration, Instant};

// ── Subject trait ─────────────────────────────────────────────────────────────

#[derive(Debug, Clone)]
pub struct QueryResult {
    pub columns: Vec<String>,
    pub rows: Vec<Vec<String>>,
    pub duration_ms: u64,
}

impl QueryResult {
    fn display(&self) {
        println!("  Columns: {}", self.columns.join(", "));
        for row in &self.rows {
            println!("  | {} |", row.join(" | "));
        }
        println!("  ({} rows, {}ms)", self.rows.len(), self.duration_ms);
    }
}

#[derive(Debug, Clone)]
pub struct User {
    pub username: String,
    pub roles: Vec<String>,
}

impl User {
    pub fn new(username: &str, roles: &[&str]) -> Self {
        User { username: username.to_string(), roles: roles.iter().map(|r| r.to_string()).collect() }
    }

    pub fn has_role(&self, role: &str) -> bool {
        self.roles.iter().any(|r| r == role)
    }
}

pub trait Database {
    fn query(&self, sql: &str, user: &User) -> Result<QueryResult, String>;
    fn execute(&self, sql: &str, user: &User) -> Result<u64, String>;
    fn connection_info(&self) -> String;
}

// ── Real Subject ───────────────────────────────────────────────────────────────

pub struct PostgresDatabase {
    host: String,
    db_name: String,
    // Simulated data store
    tables: HashMap<String, (Vec<String>, Vec<Vec<String>>)>,
}

impl PostgresDatabase {
    pub fn new(host: &str, db_name: &str) -> Self {
        let mut tables = HashMap::new();

        tables.insert("users".into(), (
            vec!["id".into(), "name".into(), "email".into(), "plan".into()],
            vec![
                vec!["1".into(), "Alice".into(), "alice@example.com".into(), "pro".into()],
                vec!["2".into(), "Bob".into(),   "bob@example.com".into(),   "free".into()],
                vec!["3".into(), "Carol".into(), "carol@example.com".into(), "enterprise".into()],
            ],
        ));

        tables.insert("audit_logs".into(), (
            vec!["id".into(), "user_id".into(), "action".into(), "timestamp".into()],
            vec![
                vec!["1".into(), "1".into(), "login".into(), "2024-01-01 09:00".into()],
                vec!["2".into(), "2".into(), "purchase".into(), "2024-01-01 10:30".into()],
            ],
        ));

        tables.insert("revenue_reports".into(), (
            vec!["month".into(), "revenue".into(), "costs".into(), "profit".into()],
            vec![
                vec!["2024-01".into(), "120000".into(), "45000".into(), "75000".into()],
                vec!["2024-02".into(), "135000".into(), "48000".into(), "87000".into()],
            ],
        ));

        PostgresDatabase { host: host.to_string(), db_name: db_name.to_string(), tables }
    }

    fn table_from_sql<'a>(&'a self, sql: &str) -> Option<&'a (Vec<String>, Vec<Vec<String>>)> {
        // Naive SQL parser: extract table name after FROM
        let lower = sql.to_lowercase();
        let from_idx = lower.find("from ")?;
        let rest = sql[from_idx + 5..].trim();
        let table_name = rest.split(|c: char| c.is_whitespace() || c == ';').next()?;
        self.tables.get(table_name)
    }
}

impl Database for PostgresDatabase {
    fn query(&self, sql: &str, _user: &User) -> Result<QueryResult, String> {
        println!("  [PostgreSQL] Executing query: {}", sql);

        // Simulate network + processing latency
        let duration_ms = 45 + (sql.len() as u64 % 30);

        match self.table_from_sql(sql) {
            Some((columns, rows)) => Ok(QueryResult {
                columns: columns.clone(),
                rows: rows.clone(),
                duration_ms,
            }),
            None => Err(format!("Table not found in query: {}", sql)),
        }
    }

    fn execute(&self, sql: &str, _user: &User) -> Result<u64, String> {
        println!("  [PostgreSQL] Executing: {}", sql);
        Ok(1) // rows affected
    }

    fn connection_info(&self) -> String {
        format!("postgresql://{}:{}", self.host, self.db_name)
    }
}

// ── Proxy 1: Caching Proxy ────────────────────────────────────────────────────
// Intercepts queries and returns cached results when available.
// Write-through: DDL/DML queries invalidate the cache.

struct CacheEntry {
    result: QueryResult,
    inserted_at: Instant,
    ttl: Duration,
}

impl CacheEntry {
    fn is_valid(&self) -> bool {
        self.inserted_at.elapsed() < self.ttl
    }
}

pub struct CachingProxy {
    inner: Box<dyn Database>,
    cache: std::cell::RefCell<HashMap<String, CacheEntry>>,
    default_ttl: Duration,
    hit_count: std::cell::Cell<u64>,
    miss_count: std::cell::Cell<u64>,
}

impl CachingProxy {
    pub fn new(inner: Box<dyn Database>, ttl_secs: u64) -> Self {
        CachingProxy {
            inner,
            cache: std::cell::RefCell::new(HashMap::new()),
            default_ttl: Duration::from_secs(ttl_secs),
            hit_count: std::cell::Cell::new(0),
            miss_count: std::cell::Cell::new(0),
        }
    }

    fn is_read_query(sql: &str) -> bool {
        let s = sql.trim().to_uppercase();
        s.starts_with("SELECT") || s.starts_with("SHOW") || s.starts_with("EXPLAIN")
    }

    pub fn stats(&self) -> (u64, u64) {
        (self.hit_count.get(), self.miss_count.get())
    }

    pub fn invalidate(&self) {
        self.cache.borrow_mut().clear();
        println!("  [Cache] Invalidated all entries.");
    }
}

impl Database for CachingProxy {
    fn query(&self, sql: &str, user: &User) -> Result<QueryResult, String> {
        if !Self::is_read_query(sql) {
            return self.inner.query(sql, user);
        }

        let cache_key = sql.trim().to_lowercase();

        // Check cache — borrow is dropped before inner.query() is called
        {
            let cache = self.cache.borrow();
            if let Some(entry) = cache.get(&cache_key) {
                if entry.is_valid() {
                    self.hit_count.set(self.hit_count.get() + 1);
                    println!("  [Cache] HIT for: {}", sql);
                    return Ok(QueryResult {
                        duration_ms: 0, // cache is instant
                        ..entry.result.clone()
                    });
                }
            }
        }

        // Cache miss — delegate to inner
        self.miss_count.set(self.miss_count.get() + 1);
        println!("  [Cache] MISS for: {}", sql);
        let result = self.inner.query(sql, user)?;

        // Store in cache
        self.cache.borrow_mut().insert(cache_key, CacheEntry {
            result: result.clone(),
            inserted_at: Instant::now(),
            ttl: self.default_ttl,
        });

        Ok(result)
    }

    fn execute(&self, sql: &str, user: &User) -> Result<u64, String> {
        // Mutations invalidate cache
        self.invalidate();
        self.inner.execute(sql, user)
    }

    fn connection_info(&self) -> String {
        format!("{} [cached, ttl={}s]", self.inner.connection_info(), self.default_ttl.as_secs())
    }
}

// ── Proxy 2: Access Control Proxy ─────────────────────────────────────────────
// Checks permissions before forwarding to the next layer (could be another proxy).

pub struct AccessControlProxy {
    inner: Box<dyn Database>,
    // Maps table keywords to required roles
    restricted_tables: HashMap<String, Vec<String>>,
}

impl AccessControlProxy {
    pub fn new(inner: Box<dyn Database>) -> Self {
        let mut restricted = HashMap::new();
        restricted.insert("audit_logs".into(),     vec!["admin".into(), "security".into()]);
        restricted.insert("revenue_reports".into(), vec!["admin".into(), "finance".into()]);

        AccessControlProxy { inner, restricted_tables: restricted }
    }

    fn check_access(&self, sql: &str, user: &User) -> Result<(), String> {
        let lower = sql.to_lowercase();
        for (table, roles) in &self.restricted_tables {
            if lower.contains(table.as_str()) {
                let has_access = roles.iter().any(|r| user.has_role(r));
                if !has_access {
                    return Err(format!(
                        "Access denied: user '{}' lacks required role ({}) for table '{}'",
                        user.username,
                        roles.join(" or "),
                        table
                    ));
                }
            }
        }
        Ok(())
    }
}

impl Database for AccessControlProxy {
    fn query(&self, sql: &str, user: &User) -> Result<QueryResult, String> {
        println!("  [ACL] Checking access for '{}'...", user.username);
        self.check_access(sql, user)?;
        self.inner.query(sql, user)
    }

    fn execute(&self, sql: &str, user: &User) -> Result<u64, String> {
        self.check_access(sql, user)?;
        self.inner.execute(sql, user)
    }

    fn connection_info(&self) -> String {
        format!("{} [access-controlled]", self.inner.connection_info())
    }
}

fn run_query(db: &dyn Database, sql: &str, user: &User) {
    println!("\nQuery: {}", sql);
    println!("  User: {} {:?}", user.username, user.roles);
    match db.query(sql, user) {
        Ok(result) => result.display(),
        Err(e) => println!("  ERROR: {}", e),
    }
}

fn main() {
    println!("=== Proxy Pattern: Database Cache + Access Control ===\n");

    // Build the proxy chain: AccessControl -> CachingProxy -> Real DB
    let real_db = Box::new(PostgresDatabase::new("db.internal:5432", "appdb"));
    let cached  = Box::new(CachingProxy::new(real_db, 300));
    let secured = AccessControlProxy::new(cached);

    let alice = User::new("alice", &["admin", "user"]);
    let bob   = User::new("bob",   &["user"]);
    let carol = User::new("carol", &["finance", "user"]);

    println!("Connection: {}", secured.connection_info());

    // ── Public table: everyone can read ──────────────────────────────────────
    run_query(&secured, "SELECT * FROM users", &alice);
    run_query(&secured, "SELECT * FROM users", &bob);  // Should be cache HIT

    // ── Restricted table: audit_logs ──────────────────────────────────────────
    run_query(&secured, "SELECT * FROM audit_logs", &alice); // admin — allowed
    run_query(&secured, "SELECT * FROM audit_logs", &bob);   // user — denied
    run_query(&secured, "SELECT * FROM audit_logs", &alice); // cache hit

    // ── Restricted table: revenue_reports ────────────────────────────────────
    run_query(&secured, "SELECT * FROM revenue_reports", &carol); // finance — allowed
    run_query(&secured, "SELECT * FROM revenue_reports", &bob);   // denied

    // ── Cache statistics ─────────────────────────────────────────────────────
    // Access the caching proxy stats by going through the chain
    println!("\n=== Summary ===");
    println!("Connection: {}", secured.connection_info());
}
