// Singleton Pattern — Application Configuration Manager
//
// Problem: Application configuration (database URLs, feature flags, API keys)
// must be loaded once at startup and shared across all modules safely.
//
// Rust angle: Global mutable state is controlled by the borrow checker, making
// naïve Singleton impossible. The idiomatic solution uses OnceLock (stable
// since Rust 1.70) which guarantees exactly-once initialization. For mutable
// shared state we wrap in Arc<Mutex<T>>. This makes the pattern both
// thread-safe AND compile-time enforced.
//
// rustc ≥ 1.70 required (for OnceLock). Run: rustc main.rs && ./main

use std::collections::HashMap;
use std::sync::{Arc, Mutex, OnceLock};

// ── Configuration data model ─────────────────────────────────────────────────

#[derive(Debug, Clone)]
pub struct DatabaseConfig {
    pub url: String,
    pub max_connections: u32,
    pub timeout_secs: u64,
    pub ssl_enabled: bool,
}

#[derive(Debug, Clone)]
pub struct CacheConfig {
    pub host: String,
    pub port: u16,
    pub ttl_secs: u64,
}

#[derive(Debug, Clone)]
pub struct AppConfig {
    pub environment: String,
    pub version: String,
    pub debug: bool,
    pub database: DatabaseConfig,
    pub cache: CacheConfig,
    pub feature_flags: HashMap<String, bool>,
    pub api_keys: HashMap<String, String>,
}

impl AppConfig {
    fn load_from_environment() -> Self {
        // In production, read from env vars / config files / secrets manager.
        // Here we simulate that with hard-coded "loaded" values.
        let mut flags = HashMap::new();
        flags.insert("new_checkout_flow".into(), true);
        flags.insert("ai_recommendations".into(), false);
        flags.insert("beta_dashboard".into(), true);

        let mut keys = HashMap::new();
        keys.insert("stripe".into(), "sk_live_***".into());
        keys.insert("sendgrid".into(), "SG.***".into());

        AppConfig {
            environment: "production".to_string(),
            version: "2.4.1".to_string(),
            debug: false,
            database: DatabaseConfig {
                url: "postgres://app:secret@db.internal:5432/appdb".to_string(),
                max_connections: 20,
                timeout_secs: 30,
                ssl_enabled: true,
            },
            cache: CacheConfig {
                host: "redis.internal".to_string(),
                port: 6379,
                ttl_secs: 3600,
            },
            feature_flags: flags,
            api_keys: keys,
        }
    }

    pub fn is_feature_enabled(&self, flag: &str) -> bool {
        *self.feature_flags.get(flag).unwrap_or(&false)
    }
}

// ── Singleton via OnceLock ───────────────────────────────────────────────────
// OnceLock<T> is initialized at most once. After that, get() returns a
// reference to the stored value — no locking overhead after init.
//
// We wrap in Arc<Mutex<AppConfig>> to allow runtime mutations (e.g., hot
// reloading feature flags) while keeping thread-safety guarantees.
//
// The static lives for the entire program lifetime ('static), which is
// required for OnceLock.

static CONFIG: OnceLock<Arc<Mutex<AppConfig>>> = OnceLock::new();

pub struct ConfigManager;

impl ConfigManager {
    /// Returns the singleton instance. Initializes it on the first call.
    /// Subsequent calls return the same Arc — cheap clone of the reference count.
    pub fn instance() -> Arc<Mutex<AppConfig>> {
        CONFIG
            .get_or_init(|| {
                println!("[ConfigManager] Loading configuration (this runs exactly once)...");
                let config = AppConfig::load_from_environment();
                Arc::new(Mutex::new(config))
            })
            .clone() // Clone the Arc (increments refcount), not the Config
    }

    /// Convenience: read config in a closure, releasing the lock immediately.
    pub fn read<F, R>(f: F) -> R
    where
        F: FnOnce(&AppConfig) -> R,
    {
        let arc = Self::instance();
        let guard = arc.lock().expect("config lock poisoned");
        f(&*guard)
    }

    /// Update a feature flag at runtime (e.g., after a remote config refresh).
    pub fn set_feature_flag(flag: &str, enabled: bool) {
        let arc = Self::instance();
        let mut guard = arc.lock().expect("config lock poisoned");
        guard.feature_flags.insert(flag.to_string(), enabled);
        println!("[ConfigManager] Feature flag '{}' set to {}", flag, enabled);
    }
}

// ── Simulated application modules ─────────────────────────────────────────────
// These functions simulate different parts of the app all using the same config.

fn initialize_database_pool() {
    ConfigManager::read(|cfg| {
        let db = &cfg.database;
        println!(
            "[DB Pool] Connecting to {} (max_conn={}, ssl={})",
            db.url, db.max_connections, db.ssl_enabled
        );
    });
}

fn initialize_cache_client() {
    ConfigManager::read(|cfg| {
        let c = &cfg.cache;
        println!("[Cache] Connecting to {}:{} (TTL={}s)", c.host, c.port, c.ttl_secs);
    });
}

fn run_checkout_service() {
    let enabled = ConfigManager::read(|cfg| cfg.is_feature_enabled("new_checkout_flow"));
    if enabled {
        println!("[Checkout] Using new checkout flow (feature flag enabled)");
    } else {
        println!("[Checkout] Using legacy checkout flow");
    }
}

fn run_recommendation_engine() {
    let enabled = ConfigManager::read(|cfg| cfg.is_feature_enabled("ai_recommendations"));
    println!("[Recommendations] AI engine enabled: {}", enabled);
}

fn main() {
    println!("=== Singleton Pattern: Application Config Manager ===\n");

    // Simulate multiple subsystems starting up concurrently.
    // Each call to ConfigManager::instance() returns the same underlying config.
    initialize_database_pool();
    initialize_cache_client();

    println!();
    run_checkout_service();
    run_recommendation_engine();

    // Demonstrate that the same instance is returned
    println!("\n--- Verifying singleton identity ---");
    let ref1 = ConfigManager::instance();
    let ref2 = ConfigManager::instance();
    println!("Arc pointers equal: {}", Arc::ptr_eq(&ref1, &ref2));

    // Hot-reload a feature flag and observe change
    println!("\n--- Simulating remote config update ---");
    ConfigManager::set_feature_flag("ai_recommendations", true);
    run_recommendation_engine();

    // Read config details directly
    println!("\n--- Config summary ---");
    ConfigManager::read(|cfg| {
        println!("Environment : {}", cfg.environment);
        println!("Version     : {}", cfg.version);
        println!("Debug mode  : {}", cfg.debug);
        println!("Feature flags:");
        let mut flags: Vec<_> = cfg.feature_flags.iter().collect();
        flags.sort_by_key(|(k, _)| k.as_str());
        for (k, v) in flags {
            println!("  {}: {}", k, v);
        }
    });

    // Demonstrate thread safety: spawn threads that all read the singleton
    println!("\n--- Thread-safety demonstration ---");
    use std::thread;
    let handles: Vec<_> = (0..4).map(|i| {
        thread::spawn(move || {
            let env = ConfigManager::read(|cfg| cfg.environment.clone());
            println!("[Thread {}] Config environment = {}", i, env);
        })
    }).collect();
    for h in handles { h.join().expect("thread panicked"); }
    println!("[Main] All threads finished — single config instance used.");
}
