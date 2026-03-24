# Design Patterns in Rust

> A comprehensive guide to all 23 Gang of Four design patterns — what they mean in Rust, how ownership changes the story, and when the pattern is worth the weight.

---

## Why Design Patterns Look Different in Rust

The Gang of Four book (1994) was written for Smalltalk and C++. Its patterns assume:

- **Shared mutable state** via pointers or references
- **Runtime polymorphism** via virtual dispatch (vtables)
- **Inheritance** as the primary mechanism for code reuse
- **Garbage collection** or manual memory management

Rust has none of these as defaults. What Rust has instead:

| OOP assumption | Rust reality |
|---|---|
| Shared mutable pointers | Ownership — one owner, borrow-checked references |
| Inheritance | Traits — composition over inheritance |
| Virtual dispatch everywhere | Generics (monomorphized, zero-cost) or `Box<dyn Trait>` (explicit choice) |
| GC / manual `free` | Deterministic drop via RAII |
| Nullable everything | `Option<T>` — absence is encoded in the type |
| Exceptions | `Result<T, E>` — errors are values |

This changes which patterns are necessary, which are trivially built-in, and which require special care.

### Patterns the type system makes unnecessary

Some GoF patterns exist purely to work around OOP limitations that Rust doesn't have:

- **Abstract Factory** — traits + associated types provide this at zero runtime cost
- **Iterator** — the `Iterator` trait is in `std`; every collection already implements it
- **Strategy** — passing a closure or a generic `Fn` parameter achieves the same goal with less ceremony
- **Template Method** — default trait method implementations serve this role directly

These patterns still appear in Rust codebases, but they're often simpler than the OOP version, or collapsed into language features.

### Patterns Rust makes harder

- **Singleton** — shared global mutable state fights the borrow checker; `OnceLock` or `OnceCell` are the safe path
- **Observer** — the subject cannot hold `&mut` references to observers it also notifies; `Box<dyn>` or `Rc<RefCell<>>` required
- **Mediator** — cyclic ownership (A → mediator → B → mediator) doesn't compile; requires `Weak<>` or IDs instead of pointers
- **Memento** — capturing state snapshots is natural, but restoring them requires `Clone` or explicit field copying

### Patterns Rust makes better

- **Builder** — consuming builders (`fn method(self) -> Self`) enforce "build exactly once" at compile time, not runtime
- **Command** — closures capture their environment safely; `Box<dyn Fn()>` or `Box<dyn FnOnce()>` express intent
- **Proxy** — `Deref` trait enables transparent proxy without any runtime overhead
- **Decorator** — ownership chains eliminate the aliasing hazards that make decoration tricky in C++

### Key Rust mechanisms used throughout

| Mechanism | Purpose |
|---|---|
| `trait Foo` | Defines an interface (replaces abstract base class) |
| `Box<dyn Foo>` | Heap-allocated, type-erased trait object (runtime dispatch) |
| `impl Foo` / generics | Static dispatch — zero-cost abstraction |
| `Rc<T>` / `Arc<T>` | Shared ownership (single-thread / multi-thread) |
| `RefCell<T>` / `Mutex<T>` | Interior mutability when needed |
| `enum` | Sum types — replace class hierarchies for closed sets of variants |
| `Clone` / `Copy` | Explicit value duplication (replaces implicit copy constructors) |

---

## Creational Patterns

Creational patterns abstract the process of object creation. In Rust, "construction" often involves the type system itself — `Option`, `Result`, `const`, and `impl` blocks all play roles that OOP languages delegate to factories.

---

### 1. Abstract Factory

**Intent:** Provide an interface for creating families of related objects without specifying their concrete types.

**Rust ownership angle:** Trait objects returned as `Box<dyn Product>` transfer ownership to the caller. Because Rust has no inheritance, each "factory" is a trait whose methods return `Box<dyn T>` for each product type. Generic associated types (GATs, stabilized in 1.65) allow associated return types without boxing.

**Rust vs. OOP:** OOP uses an abstract class with virtual factory methods. In Rust the factory *is* a trait; there's no abstract class. Implementors produce different concrete types but share the same trait-bound API. Generics let the compiler monomorphize the factory and eliminate virtual calls entirely when the concrete factory is known at compile time.

**When to use:** UI toolkits, platform-specific driver families, test doubles where you swap an entire family of collaborators at once. If only *one* product varies, prefer a simpler Factory Method.

**Alternatives in Rust:** A module with free functions returning `Box<dyn T>`, or a generic function parameterized on the factory type.

```rust
trait Button { fn render(&self); }
trait Checkbox { fn toggle(&self); }

trait UiFactory {
    fn create_button(&self) -> Box<dyn Button>;
    fn create_checkbox(&self) -> Box<dyn Checkbox>;
}

struct DarkTheme;
impl UiFactory for DarkTheme {
    fn create_button(&self) -> Box<dyn Button> { Box::new(DarkButton) }
    fn create_checkbox(&self) -> Box<dyn Checkbox> { Box::new(DarkCheckbox) }
}

// Usage: the caller only knows UiFactory — concrete type is opaque
fn build_ui(factory: &dyn UiFactory) {
    let btn = factory.create_button();
    btn.render();
}
```

---

### 2. Builder

**Intent:** Separate complex object construction from its representation, allowing step-by-step configuration.

**Rust ownership angle:** The idiomatic Rust builder uses a *consuming* pattern: each setter takes `self` by value (moves it) and returns a new `Self`. `build()` consumes the builder and produces the final value. This means a partially-configured builder cannot be used after `build()` — the compiler enforces it. Contrast with the *reference* builder pattern (`fn method(&mut self) -> &mut Self`) which is less strict but allows builder reuse.

**Rust vs. OOP:** OOP builders often hold a reference to the object being built (or are the object). Rust builders typically own their data outright. There's no need for a `Director` class — the builder chain *is* the direction.

**When to use:** Constructors with more than ~4 parameters, especially when many are optional. Also excellent for fluent DSLs (query builders, CLI parsers, HTTP clients).

**Alternatives in Rust:** Struct literal with `..Default::default()` for simple cases. `config` crates like `figment` for layered configuration.

```rust
struct QueryBuilder { table: String, limit: Option<usize>, filter: Option<String> }

impl QueryBuilder {
    fn new(table: &str) -> Self {
        QueryBuilder { table: table.into(), limit: None, filter: None }
    }
    fn limit(mut self, n: usize) -> Self { self.limit = Some(n); self }
    fn filter(mut self, f: &str) -> Self { self.filter = Some(f.into()); self }

    fn build(self) -> String {
        let mut q = format!("SELECT * FROM {}", self.table);
        if let Some(f) = self.filter { q.push_str(&format!(" WHERE {f}")); }
        if let Some(n) = self.limit  { q.push_str(&format!(" LIMIT {n}")); }
        q
    }
}

// builder is moved into build(); can't use it after
let sql = QueryBuilder::new("users").filter("active = 1").limit(50).build();
```

---

### 3. Factory Method

**Intent:** Define an interface for creating an object, but let subclasses decide which class to instantiate.

**Rust ownership angle:** "Subclassing" doesn't exist; the factory method becomes a trait method with a default or required implementation. Types returned are owned — the factory always transfers ownership to the caller, which sidesteps the lifetime questions that factory methods in C++ often create.

**Rust vs. OOP:** In OOP, the template class calls its own (overridable) factory method. In Rust, the trait defines the factory method, and each `impl` block provides the concrete product. Often you'll see this as a `new()` associated function on the trait itself, or a `create()` method.

**When to use:** When a trait needs to express "implementors know how to produce a related object" — e.g., a `Transport` trait that creates its own `Connection` type. Also when centralizing object construction logic for testability.

**Alternatives in Rust:** Free functions, associated functions, or simply constructing structs directly. If the product type is always the same, a factory method adds no value.

```rust
trait Parser {
    type Output;
    fn parse(&self, input: &str) -> Option<Self::Output>;
    // Factory method — each parser creates its own error type
    fn parse_or_error(&self, input: &str) -> Result<Self::Output, String> {
        self.parse(input).ok_or_else(|| format!("Failed to parse: {input}"))
    }
}

struct IntParser;
impl Parser for IntParser {
    type Output = i64;
    fn parse(&self, input: &str) -> Option<i64> { input.trim().parse().ok() }
}
```

---

### 4. Prototype

**Intent:** Specify the kinds of objects to create using a prototypical instance, and create new objects by copying it.

**Rust ownership angle:** Rust has no implicit copy; duplication is *opt-in* via `Clone`. The `Clone` trait *is* the Prototype pattern. Implementing `Clone` is usually a `#[derive]` away. For deep cloning of heap-allocated data, `Arc::clone` creates a new reference (cheap) while `.as_ref().clone()` creates a deep copy (expensive but correct).

**Rust vs. OOP:** OOP prototypes typically use a virtual `clone()` method. Rust's `Clone` is the standard library equivalent. The difference: Rust distinguishes `Copy` (trivial, bitwise, no heap) from `Clone` (may allocate). This precision prevents accidentally shallow-copying something that should be deep-copied.

**When to use:** When constructing an object is expensive but modifying a copy is cheap. Configuration objects that share a base and diverge slightly. Object pools.

**Alternatives in Rust:** `Default` trait for zero-value starting points. Builder with preset configurations.

```rust
#[derive(Clone, Debug)]
struct ConnectionConfig {
    host: String,
    port: u16,
    timeout_ms: u64,
    max_retries: u32,
}

impl ConnectionConfig {
    fn for_production() -> Self {
        ConnectionConfig { host: "db.prod.example.com".into(), port: 5432,
                           timeout_ms: 5000, max_retries: 3 }
    }
}

// Prototype pattern: clone the base config and modify
let prod = ConnectionConfig::for_production();
let replica = ConnectionConfig { host: "db-replica.prod.example.com".into(), ..prod.clone() };
let dev     = ConnectionConfig { host: "localhost".into(), timeout_ms: 30_000, ..prod.clone() };
```

---

### 5. Singleton

**Intent:** Ensure a class has only one instance, and provide global access to it.

**Rust ownership angle:** This is the most friction-heavy GoF pattern in Rust. Global mutable state requires `unsafe` or synchronization primitives because the borrow checker cannot track aliasing across thread boundaries at compile time. The safe idiomatic solution uses `OnceLock<T>` (stable since 1.70) for thread-safe lazy initialization, or `LazyLock<T>` (stable since 1.80).

**Rust vs. OOP:** OOP singletons use a private static pointer and a `getInstance()` method. Rust requires explicit synchronization: `OnceLock`, `Mutex`, or `RwLock`. Because Rust tracks `Send`/`Sync` bounds, attempting to share a non-thread-safe singleton across threads is a compile error.

**When to use:** Global read-mostly configuration, loggers, metrics registries. If the singleton needs to be mutable, prefer a `Mutex<T>` inside it. Consider whether dependency injection would be cleaner.

**Alternatives in Rust:** Pass configuration as function arguments (explicit DI). Use `Arc<T>` shared across threads. Use a crate like `once_cell` for ergonomics.

```rust
use std::sync::OnceLock;

#[derive(Debug)]
struct Config { log_level: String, max_connections: u32 }

static CONFIG: OnceLock<Config> = OnceLock::new();

fn get_config() -> &'static Config {
    CONFIG.get_or_init(|| Config {
        log_level: std::env::var("LOG_LEVEL").unwrap_or_else(|_| "info".into()),
        max_connections: 100,
    })
}

fn main() {
    let cfg = get_config();
    println!("Log level: {}", cfg.log_level);
    // Same instance every time; initialization runs exactly once
    assert!(std::ptr::eq(get_config(), get_config()));
}
```

---

## Structural Patterns

Structural patterns deal with how objects and classes are composed. Rust's ownership model means "composition" often looks different: you're composing owned values, not shared references, which eliminates a whole class of aliasing bugs.

---

### 6. Adapter

**Intent:** Convert the interface of a class into another interface clients expect, enabling incompatible interfaces to work together.

**Rust ownership angle:** The adapter wraps an existing type (by value or by `Box<dyn>`) and implements a different trait. Ownership is transferred into the adapter on construction. If the adaptee must outlive the adapter or be shared, use `Arc<T>`. The `From` and `Into` standard library traits are the built-in adapter pattern for value conversion.

**Rust vs. OOP:** OOP adapters use inheritance (class adapter) or composition (object adapter). Rust only has composition — you always hold the adaptee as a field. The `From`/`Into` machinery (`impl From<OldType> for NewType`) is idiomatic for type-level adaptation.

**When to use:** Integrating third-party libraries with incompatible interfaces, wrapping C FFI types behind safe Rust APIs, or harmonizing multiple implementations behind one trait.

**Alternatives in Rust:** `From`/`Into` for value conversions. `Deref` coercions for transparent newtype wrappers.

```rust
// Existing "adaptee" — incompatible interface
struct LegacyLogger { prefix: String }
impl LegacyLogger {
    fn log_message(&self, msg: &str) { println!("{}: {}", self.prefix, msg); }
}

// Target interface we want to program against
trait Logger { fn log(&self, level: &str, msg: &str); }

// Adapter
struct LegacyLoggerAdapter(LegacyLogger);

impl Logger for LegacyLoggerAdapter {
    fn log(&self, level: &str, msg: &str) {
        self.0.log_message(&format!("[{level}] {msg}"));
    }
}

fn use_logger(logger: &dyn Logger) { logger.log("INFO", "System started"); }

let legacy = LegacyLogger { prefix: "APP".into() };
use_logger(&LegacyLoggerAdapter(legacy));
```

---

### 7. Bridge

**Intent:** Decouple an abstraction from its implementation so both can vary independently.

**Rust ownership angle:** The bridge holds its implementation as `Box<dyn ImplTrait>` or a generic type parameter. The generic approach (`struct Abstraction<I: Impl>`) is zero-cost but fixes the implementation type at compile time. `Box<dyn Impl>` allows runtime switching but incurs a heap allocation and virtual dispatch.

**Rust vs. OOP:** OOP bridges use an abstract class holding a pointer to an abstract implementation. Rust replaces both with traits. The key insight is identical: separate the "what" (abstraction trait) from the "how" (implementation trait).

**When to use:** When you need to switch implementations at runtime (different databases, renderers, serializers), or when both the abstraction and its implementation hierarchies need to grow independently.

**Alternatives in Rust:** Strategy pattern (similar structure, different intent). Trait objects directly without a bridge wrapper. Feature flags to select implementations at compile time.

```rust
trait Renderer { fn render_circle(&self, x: f64, y: f64, r: f64); }

struct SvgRenderer;
impl Renderer for SvgRenderer {
    fn render_circle(&self, x: f64, y: f64, r: f64) {
        println!(r#"<circle cx="{x}" cy="{y}" r="{r}"/>"#);
    }
}

struct CanvasRenderer;
impl Renderer for CanvasRenderer {
    fn render_circle(&self, x: f64, y: f64, r: f64) {
        println!("ctx.arc({x}, {y}, {r}, 0, 2*Math.PI);");
    }
}

// Abstraction — does not know which renderer it's talking to
struct Circle { x: f64, y: f64, radius: f64, renderer: Box<dyn Renderer> }
impl Circle {
    fn draw(&self) { self.renderer.render_circle(self.x, self.y, self.radius); }
}

let c = Circle { x: 50.0, y: 50.0, radius: 25.0, renderer: Box::new(SvgRenderer) };
c.draw(); // <circle cx="50" cy="50" r="25"/>
```

---

### 8. Composite

**Intent:** Compose objects into tree structures to represent part-whole hierarchies, letting clients treat individual objects and compositions uniformly.

**Rust ownership angle:** Tree nodes own their children (`Vec<Box<dyn Component>>`). This is the canonical recursive `Box` pattern in Rust — `Box` breaks the recursive size computation so the struct has a known size. Each node owns its subtree; dropping a node drops the entire subtree automatically via RAII.

**Rust vs. OOP:** OOP composites rely on virtual methods and dynamic dispatch. Rust's version is structurally identical but uses `Box<dyn Trait>`. An alternative is an enum-based tree (`enum Node { Leaf(Leaf), Branch(Branch) }`), which is closed (fixed set of variants) but avoids heap allocation per node and allows exhaustive pattern matching.

**When to use:** File systems, UI component trees, scene graphs, expression trees, document object models. Prefer enum-based trees when the set of node types is fixed.

**Alternatives in Rust:** Enum tree (closed, fast, no heap), arena-based trees with indices (good for graphs with shared ownership), `petgraph` for graph structures.

```rust
trait Component { fn size(&self) -> u64; fn name(&self) -> &str; }

struct File { name: String, bytes: u64 }
impl Component for File {
    fn size(&self) -> u64 { self.bytes }
    fn name(&self) -> &str { &self.name }
}

struct Directory { name: String, children: Vec<Box<dyn Component>> }
impl Directory {
    fn add(&mut self, c: impl Component + 'static) { self.children.push(Box::new(c)); }
}
impl Component for Directory {
    fn size(&self) -> u64 { self.children.iter().map(|c| c.size()).sum() }
    fn name(&self) -> &str { &self.name }
}

let mut root = Directory { name: "/".into(), children: vec![] };
root.add(File { name: "README.md".into(), bytes: 4096 });
root.add(File { name: "main.rs".into(), bytes: 8192 });
println!("{} total: {} bytes", root.name(), root.size()); // 12288
```

---

### 9. Decorator

**Intent:** Attach additional responsibilities to an object dynamically, as a flexible alternative to subclassing for extending functionality.

**Rust ownership angle:** Each decorator takes ownership of the inner handler (`Box<dyn Trait>`), forming a chain of owned objects. The outermost decorator is the only live reference to the chain — there's no shared aliasing. When the outer decorator is dropped, the entire chain is dropped in order. This ownership chain makes Rust decorators *safer* than OOP versions, where the decorator and decorated object can hold circular references.

**Rust vs. OOP:** OOP decorators inherit from the same abstract base class as the component. Rust decorators implement the same trait. Because there's no inheritance, you can't accidentally override a method you didn't intend to. Closures can also serve as lightweight decorators for single-method traits.

**When to use:** Middleware pipelines (HTTP, logging, auth), I/O stream wrapping (`BufReader<File>` in std is a classic decorator), adding retry/cache/metrics logic around a core operation.

**Alternatives in Rust:** Closures for single-operation decoration. `tower::Layer` in the async ecosystem is a formalized decorator for services.

```rust
trait DataSource { fn write(&self, data: &str); fn read(&self) -> String; }

struct FileDataSource { filename: String }
impl DataSource for FileDataSource {
    fn write(&self, data: &str) { /* write to disk */ let _ = data; }
    fn read(&self) -> String { format!("contents of {}", self.filename) }
}

struct EncryptionDecorator { inner: Box<dyn DataSource> }
impl DataSource for EncryptionDecorator {
    fn write(&self, data: &str) { self.inner.write(&format!("ENCRYPTED({})", data)); }
    fn read(&self) -> String { format!("DECRYPTED({})", self.inner.read()) }
}

struct CompressionDecorator { inner: Box<dyn DataSource> }
impl DataSource for CompressionDecorator {
    fn write(&self, data: &str) { self.inner.write(&format!("COMPRESSED({})", data)); }
    fn read(&self) -> String { format!("DECOMPRESSED({})", self.inner.read()) }
}

// Stack: Compression(Encryption(File))
let source: Box<dyn DataSource> = Box::new(CompressionDecorator {
    inner: Box::new(EncryptionDecorator {
        inner: Box::new(FileDataSource { filename: "data.bin".into() }),
    }),
});
source.write("Hello, world!");
println!("{}", source.read());
```

---

### 10. Facade

**Intent:** Provide a simplified interface to a complex subsystem.

**Rust ownership angle:** The facade owns or borrows its subsystem components. Usually it owns them (`struct Facade { subsystem_a: SubsystemA, ... }`) since the facade is the sole entry point. This ownership makes it clear that the subsystem lives *inside* the facade and cannot be used independently once the facade is constructed.

**Rust vs. OOP:** Structurally identical — the facade is a struct with methods. No inheritance needed. The pattern is simpler in Rust because there's no temptation to make the facade extend a subsystem class.

**When to use:** Simplifying complex library APIs, providing a high-level API over a group of collaborating modules, reducing coupling between application code and a complex subsystem.

**Alternatives in Rust:** A module with re-exported items and `pub(crate)` visibility restricts access naturally without requiring an explicit facade struct.

```rust
struct VideoConverter {
    codec: CodecFactory,
    bitrateReader: BitrateReader,
    audioMixer: AudioMixer,
}

impl VideoConverter {
    pub fn convert(&self, filename: &str, format: &str) -> Vec<u8> {
        // Hides the complexity of codec negotiation, bitrate calculation,
        // audio mixing, and format muxing behind a single call.
        println!("Converting {filename} to {format}...");
        vec![] // simplified
    }
}

// Client only sees convert() — the subsystem is invisible
struct CodecFactory;
struct BitrateReader;
struct AudioMixer;

let converter = VideoConverter {
    codec: CodecFactory, bitrateReader: BitrateReader, audioMixer: AudioMixer
};
converter.convert("movie.avi", "mp4");
```

---

### 11. Flyweight

**Intent:** Use sharing to efficiently support a large number of fine-grained objects by storing intrinsic state externally and sharing it.

**Rust ownership angle:** Flyweights are naturally expressed with `Rc<T>` (single-thread) or `Arc<T>` (multi-thread) shared references. The intrinsic (shared, immutable) state lives inside the `Rc`/`Arc`; the extrinsic (unique per use-site) state is passed as arguments. Because Rust's type system distinguishes shared (`&T`) from exclusive (`&mut T`) references, there's no risk of one consumer accidentally mutating the shared flyweight state.

**Rust vs. OOP:** OOP flyweights use a factory that caches shared instances. Rust's `Arc::clone` is cheap (reference count increment) and the shared data is immutable by default. No factory class needed — a `HashMap<Key, Arc<FlyweightData>>` held in a simple struct is sufficient.

**When to use:** Rendering large numbers of similar objects (particles, glyphs, tiles), interning strings, sharing immutable configuration across many instances.

**Alternatives in Rust:** String interning crates (`string-interner`). `Cow<str>` for strings that are *usually* shared but sometimes owned.

```rust
use std::collections::HashMap;
use std::sync::Arc;

#[derive(Debug)]
struct GlyphStyle { font: String, size: u16, color: u32 } // intrinsic (shared)

struct GlyphFactory { cache: HashMap<String, Arc<GlyphStyle>> }

impl GlyphFactory {
    fn get(&mut self, font: &str, size: u16, color: u32) -> Arc<GlyphStyle> {
        let key = format!("{font}-{size}-{color:06X}");
        self.cache.entry(key).or_insert_with(|| Arc::new(GlyphStyle {
            font: font.into(), size, color,
        })).clone()
    }
}

struct Glyph { ch: char, x: f32, y: f32, style: Arc<GlyphStyle> } // extrinsic: x,y

let mut factory = GlyphFactory { cache: HashMap::new() };
let style = factory.get("Arial", 12, 0x000000);
// Thousands of glyphs share the same Arc<GlyphStyle> — only one allocation
let glyphs: Vec<Glyph> = "Hello, Rust!".chars().enumerate().map(|(i, ch)| {
    Glyph { ch, x: i as f32 * 8.0, y: 0.0, style: Arc::clone(&style) }
}).collect();
println!("{} glyphs, {} unique styles", glyphs.len(), factory.cache.len());
```

---

### 12. Proxy

**Intent:** Provide a surrogate or placeholder for another object to control access, add lazy initialization, logging, or caching.

**Rust ownership angle:** Rust's `Deref` trait allows a proxy struct to behave like the underlying type transparently (smart pointer style). For non-transparent proxies that intercept calls, implement the same trait as the real subject. The ownership model ensures the proxy is the sole path to the real object, making access control enforceable by construction.

**Rust vs. OOP:** OOP proxies inherit from the same class as the real subject. Rust proxies implement the same trait. `Box<T>`, `Rc<T>`, `Arc<T>`, `Mutex<T>`, and `RefCell<T>` are all standard library proxies — they wrap a value and control how it's accessed. The pattern is deeply embedded in Rust's standard library.

**When to use:** Lazy initialization of expensive objects, access control (capability tokens), remote object proxies, caching proxies, logging/monitoring wrappers.

**Alternatives in Rust:** `Lazy<T>` / `OnceLock<T>` for lazy init. `Mutex<T>` for synchronized access. `Arc<dyn Trait>` for remote/shared subject proxies.

```rust
trait Database { fn query(&self, sql: &str) -> Vec<String>; }

struct RealDatabase { url: String }
impl Database for RealDatabase {
    fn query(&self, sql: &str) -> Vec<String> {
        println!("[DB] Executing: {sql}");
        vec!["row1".into(), "row2".into()] // simulated
    }
}

// Caching proxy
struct CachedDatabase {
    inner: Box<dyn Database>,
    cache: std::collections::HashMap<String, Vec<String>>,
}
impl Database for CachedDatabase {
    fn query(&self, sql: &str) -> Vec<String> {
        // Interior mutability would be needed here for a real cache (RefCell)
        println!("[Cache] Miss for: {sql}");
        self.inner.query(sql)
    }
}

fn run_query(db: &dyn Database, sql: &str) {
    let rows = db.query(sql);
    println!("Got {} rows", rows.len());
}

let real = RealDatabase { url: "postgres://localhost/mydb".into() };
let proxy = CachedDatabase { inner: Box::new(real), cache: Default::default() };
run_query(&proxy, "SELECT * FROM users");
```

---

## Behavioral Patterns

Behavioral patterns are concerned with algorithms and the assignment of responsibilities between objects. Many of these patterns revolve around "who calls whom" — a problem Rust handles with trait objects, closures, and channels.

---

### 13. Chain of Responsibility

**Intent:** Pass a request along a chain of handlers, where each handler decides to process it or pass it to the next.

**Rust ownership angle:** Handlers can be arranged as a `Vec<Box<dyn Handler>>` (the iterator approach) or as a linked list where each node owns the next (`Option<Box<dyn Handler>>`). The linked-list approach mirrors the classic GoF structure; the `Vec` approach is often simpler and more performant. Because each handler is an owned value, the chain is a tree of ownership with clear RAII semantics.

**Rust vs. OOP:** OOP chains use pointer-linked handler objects that call each other. Rust can do the same via `Box<dyn>`, but a `Vec`-based pipeline is often more idiomatic. Closures in a `Vec<Box<dyn Fn(Request) -> Option<Response>>>` make the pattern very lightweight.

**When to use:** Event handling pipelines, input validation cascades, middleware (if you need handlers to be able to short-circuit the chain). If handlers can't skip, prefer a simple iterator over all handlers.

**Alternatives in Rust:** Closure pipelines, `tower::Service` middleware stacks, `Iterator::filter_map` for transformation chains.

```rust
#[derive(Debug, Clone)]
struct Request { level: u8, message: String }

trait Handler: Send {
    fn handle(&self, req: &Request) -> bool; // returns true if handled
    fn next(&self) -> Option<&dyn Handler> { None }
}

struct InfoHandler { successor: Option<Box<dyn Handler>> }
impl Handler for InfoHandler {
    fn handle(&self, req: &Request) -> bool {
        if req.level == 1 {
            println!("[INFO] {}", req.message);
            true
        } else {
            self.successor.as_ref().map(|h| h.handle(req)).unwrap_or(false)
        }
    }
}

struct ErrorHandler;
impl Handler for ErrorHandler {
    fn handle(&self, req: &Request) -> bool {
        println!("[ERROR] {}", req.message); true
    }
}

let chain = InfoHandler {
    successor: Some(Box::new(ErrorHandler))
};
chain.handle(&Request { level: 1, message: "System OK".into() });
chain.handle(&Request { level: 3, message: "Disk full".into() });
```

---

### 14. Command

**Intent:** Encapsulate a request as an object, allowing parameterization, queuing, logging, and undoable operations.

**Rust ownership angle:** Commands are naturally expressed as `Box<dyn Fn()>` or `Box<dyn FnOnce()>`. `FnOnce` is ideal for commands that consume their captured environment (e.g., sending a message). `Fn` is for repeatable commands. For undoable commands, define a `Command` trait with `execute(&mut self)` and `undo(&mut self)` methods. Closures capture their environment by value or reference — ownership rules ensure captured resources are live when the command executes.

**Rust vs. OOP:** OOP commands are classes implementing a `Command` interface. Rust commands can be closures — no boilerplate class required. Trait objects (`Box<dyn Command>`) are used when commands need associated state that closures can't easily express (e.g., undo history).

**When to use:** Undo/redo systems, transactional operations, job queues, macro recording, scheduling deferred work.

**Alternatives in Rust:** Closures in a `VecDeque<Box<dyn FnOnce()>>` for simple job queues. Message-passing via channels for async command dispatch.

```rust
trait Command {
    fn execute(&mut self);
    fn undo(&mut self);
    fn description(&self) -> &str;
}

struct SetValueCommand { target: i32, old_value: i32, new_value: i32 }
impl Command for SetValueCommand {
    fn execute(&mut self) {
        println!("Set: {} -> {}", self.old_value, self.new_value);
        self.target = self.new_value;
    }
    fn undo(&mut self) {
        println!("Undo: {} -> {}", self.new_value, self.old_value);
        self.target = self.old_value;
    }
    fn description(&self) -> &str { "SetValue" }
}

struct CommandHistory { history: Vec<Box<dyn Command>> }
impl CommandHistory {
    fn execute(&mut self, mut cmd: Box<dyn Command>) {
        cmd.execute();
        self.history.push(cmd);
    }
    fn undo_last(&mut self) {
        if let Some(mut cmd) = self.history.pop() { cmd.undo(); }
    }
}
```

---

### 15. Interpreter

**Intent:** Define a grammatical representation for a language and provide an interpreter to deal with that grammar.

**Rust ownership angle:** Expression trees are naturally `Box<dyn Expr>` (dynamic dispatch, open set of expressions) or `enum Expr { ... }` (static dispatch, closed set). The enum approach is generally preferred in Rust: it's allocated contiguously, allows exhaustive `match`, and avoids vtable overhead. Tree nodes own their children via `Box<Expr>` to break the recursive size cycle.

**Rust vs. OOP:** OOP interpreters use a visitor or recursive virtual dispatch. Rust `enum` + `match` is the idiomatic recursive interpreter. The compiler warns on non-exhaustive matches, making it harder to forget a case.

**When to use:** Domain-specific languages, configuration expression evaluators, template engines, query parsers. For production language work, consider parser generator crates (`pest`, `nom`, `lalrpop`).

**Alternatives in Rust:** `pest` or `nom` for parsing, then an enum AST. `logos` for lexing.

```rust
enum Expr {
    Num(f64),
    Add(Box<Expr>, Box<Expr>),
    Mul(Box<Expr>, Box<Expr>),
    Neg(Box<Expr>),
}

impl Expr {
    fn eval(&self) -> f64 {
        match self {
            Expr::Num(n)    => *n,
            Expr::Add(a, b) => a.eval() + b.eval(),
            Expr::Mul(a, b) => a.eval() * b.eval(),
            Expr::Neg(e)    => -e.eval(),
        }
    }
}

// (3 + 4) * -2  =  -14
let expr = Expr::Mul(
    Box::new(Expr::Add(Box::new(Expr::Num(3.0)), Box::new(Expr::Num(4.0)))),
    Box::new(Expr::Neg(Box::new(Expr::Num(2.0)))),
);
println!("Result: {}", expr.eval()); // -14
```

---

### 16. Iterator

**Intent:** Provide a way to sequentially access elements of a collection without exposing its underlying representation.

**Rust ownership angle:** `Iterator` is a first-class standard library trait. Implementing it means providing `fn next(&mut self) -> Option<Self::Item>`. Rust distinguishes:
- `into_iter()` — consuming iterator, takes ownership of items (`Item = T`)
- `iter()` — shared reference iterator (`Item = &T`)
- `iter_mut()` — exclusive reference iterator (`Item = &mut T`)

This three-way split prevents common bugs: you cannot accidentally consume an element when you only wanted to read it.

**Rust vs. OOP:** OOP iterators require separate `Iterator` and `Iterable` interfaces, often with checked exceptions. Rust's `Option<Item>` replaces hasNext/next with a single `next()` call. The entire `std::iter` adapter chain (`map`, `filter`, `flat_map`, `take`, `zip`, ...) composes lazily and is often zero-overhead thanks to inlining.

**When to use:** Any sequential access. The `Iterator` trait should be the *first* thing you implement for any collection type. Use `impl Iterator` as a return type to hide the concrete iterator type.

**Alternatives in Rust:** `for` loops (desugared to `IntoIterator`). Async streams for async iteration (`futures::Stream`).

```rust
struct Fibonacci { a: u64, b: u64 }
impl Fibonacci {
    fn new() -> Self { Fibonacci { a: 0, b: 1 } }
}

impl Iterator for Fibonacci {
    type Item = u64;
    fn next(&mut self) -> Option<u64> {
        let next = self.a;
        (self.a, self.b) = (self.b, self.a + self.b);
        Some(next) // infinite iterator — use .take(n) to bound it
    }
}

// Compose with the full adapter ecosystem:
let sum: u64 = Fibonacci::new()
    .take_while(|&n| n < 1000)
    .filter(|n| n % 2 == 0)
    .sum();
println!("Sum of even Fibonacci numbers below 1000: {sum}"); // 798
```

---

### 17. Mediator

**Intent:** Define an object that encapsulates how a set of objects interact, promoting loose coupling by preventing objects from referring to each other explicitly.

**Rust ownership angle:** This is one of the trickier patterns. In OOP, each colleague holds a pointer back to the mediator. In Rust, bidirectional references create ownership cycles: if A owns mediator and mediator owns A, neither can be dropped. Solutions:
1. **ID-based:** colleagues are identified by IDs; the mediator owns them all in a `HashMap`. Colleagues send messages by ID, not by reference.
2. **`Weak<>`:** colleagues hold `Weak<Mediator>` (non-owning), and the mediator holds `Arc<Colleague>`.
3. **Channel-based:** colleagues communicate via `mpsc` channels; the mediator is the routing loop.

**Rust vs. OOP:** OOP mediators work via virtual method calls through back-pointers. Rust requires explicit ownership management. The channel-based approach is often most idiomatic: it's naturally concurrent, avoids aliasing, and uses established Rust primitives.

**When to use:** Chat systems, air traffic control simulations, UI component coordination, anything where N objects all need to communicate without becoming fully coupled.

**Alternatives in Rust:** Channels (`std::sync::mpsc`, `crossbeam`, `tokio::sync`). Event buses. The message-passing style is more idiomatic than the back-pointer style in Rust.

```rust
use std::collections::HashMap;

// ID-based mediator: colleagues identified by string ID, owned by the mediator
struct ChatRoom {
    users: HashMap<String, Vec<String>>, // name -> message inbox
}

impl ChatRoom {
    fn new() -> Self { ChatRoom { users: HashMap::new() } }

    fn join(&mut self, name: &str) {
        self.users.insert(name.into(), Vec::new());
        println!("{name} joined the chat");
    }

    fn send(&mut self, from: &str, to: &str, msg: &str) {
        println!("[{from} -> {to}]: {msg}");
        if let Some(inbox) = self.users.get_mut(to) {
            inbox.push(format!("From {from}: {msg}"));
        }
    }

    fn broadcast(&mut self, from: &str, msg: &str) {
        let names: Vec<String> = self.users.keys()
            .filter(|n| n.as_str() != from).cloned().collect();
        for name in names { self.send(from, &name, msg); }
    }
}

let mut room = ChatRoom::new();
room.join("Alice");
room.join("Bob");
room.join("Carol");
room.broadcast("Alice", "Hello everyone!");
room.send("Bob", "Alice", "Hey Alice!");
```

---

### 18. Memento

**Intent:** Without violating encapsulation, capture and externalize an object's internal state so it can be restored later.

**Rust ownership angle:** `Clone` makes Memento natural — the originator clones its internal state into a memento struct. The caretaker holds `Vec<Memento>` for undo history. Because Rust data is immutable by default, mementos are naturally "frozen" snapshots. The originator and memento can be separate structs; private fields in the originator prevent external mutation of captured state.

**Rust vs. OOP:** OOP mementos use inner classes or friend access to allow the originator's private state to be captured. Rust uses module-level privacy: the memento and originator are in the same module, so the originator can construct a memento from its private fields. External code holds the memento value but cannot inspect its internals if the fields are private.

**When to use:** Undo/redo in editors, game save states, transactional operations that need rollback, debugging snapshots.

**Alternatives in Rust:** Serializing state to JSON/bincode for persistent snapshots. `Arc<State>` for immutable snapshots shared across threads.

```rust
// Keep Memento fields private — only TextEditor can create/read them
mod editor {
    #[derive(Clone)]
    pub struct Memento { content: String, cursor: usize }

    pub struct TextEditor { content: String, cursor: usize }
    impl TextEditor {
        pub fn new() -> Self { TextEditor { content: String::new(), cursor: 0 } }
        pub fn type_text(&mut self, text: &str) {
            self.content.insert_str(self.cursor, text);
            self.cursor += text.len();
        }
        pub fn save(&self) -> Memento {
            Memento { content: self.content.clone(), cursor: self.cursor }
        }
        pub fn restore(&mut self, m: Memento) {
            self.content = m.content;
            self.cursor = m.cursor;
        }
        pub fn content(&self) -> &str { &self.content }
    }
}

use editor::{TextEditor};

let mut editor = TextEditor::new();
editor.type_text("Hello");
let snap1 = editor.save();
editor.type_text(", World!");
let snap2 = editor.save();
println!("Current: {}", editor.content()); // Hello, World!
editor.restore(snap1);
println!("After undo: {}", editor.content()); // Hello
```

---

### 19. Observer

**Intent:** Define a one-to-many dependency so that when one object changes state, all its dependents are notified and updated automatically.

**Rust ownership angle:** The subject holds `Vec<Box<dyn Observer>>` — it *owns* the observers. This prevents observers from being used externally after they're registered (unless you use `Rc<RefCell<>>` or `Arc<Mutex<>>`). For multi-threaded pub/sub, use `Arc<Mutex<dyn Observer + Send>>` or channels. Unsubscription requires an ID-based approach since `Box<dyn>` can't be compared by pointer equality.

**Rust vs. OOP:** OOP subjects hold weak/shared references so observers can outlive the subject. Rust's ownership rules make this explicit: `Box<dyn>` = subject owns the observer; `Rc<RefCell<>>` = shared ownership with runtime borrow checking; `Arc<Mutex<>>` = thread-safe shared ownership.

**When to use:** Event systems, reactive UIs, game entity communication, publish-subscribe systems, model-view coordination.

**Alternatives in Rust:** Channels for decoupled event dispatch. `tokio::sync::broadcast` for multi-consumer async events. The `notify` crate for file system events.

```rust
trait Observer { fn id(&self) -> u64; fn update(&mut self, value: f64); }

struct PriceDisplay { id: u64, name: String }
impl Observer for PriceDisplay {
    fn id(&self) -> u64 { self.id }
    fn update(&mut self, value: f64) { println!("[{}] Price: ${:.2}", self.name, value); }
}

struct Subject { observers: Vec<Box<dyn Observer>>, value: f64 }
impl Subject {
    fn subscribe(&mut self, obs: Box<dyn Observer>) { self.observers.push(obs); }
    fn unsubscribe(&mut self, id: u64) { self.observers.retain(|o| o.id() != id); }
    fn set_value(&mut self, v: f64) {
        self.value = v;
        for obs in &mut self.observers { obs.update(v); }
    }
}

let mut subject = Subject { observers: vec![], value: 0.0 };
subject.subscribe(Box::new(PriceDisplay { id: 1, name: "Dashboard".into() }));
subject.subscribe(Box::new(PriceDisplay { id: 2, name: "Mobile App".into() }));
subject.set_value(142.50);
subject.unsubscribe(2);
subject.set_value(143.10); // only Dashboard notified
```

---

### 20. State

**Intent:** Allow an object to alter its behavior when its internal state changes, appearing to change its class.

**Rust ownership angle:** Rust's `enum` is the natural fit for State. Each variant holds variant-specific data. Transitions are explicit `match` arms that return the new state. The type system ensures all states and transitions are handled exhaustively — the compiler will warn if a new state is added without updating the match. For OOP-style state objects, `Box<dyn State>` works but loses exhaustiveness checking.

**Rust vs. OOP:** OOP State stores the current state as a pointer to a polymorphic `State` object, swapping the pointer on transitions. In Rust, an `enum` holds the state as a value, and transitions consume and produce new values. This eliminates null state bugs: if you're in a state, the data for that state is guaranteed to be present and of the right type.

**When to use:** Traffic lights, TCP connection state machines, workflow/document lifecycle, game entity AI, parser states. Enums are preferred for closed state sets. `Box<dyn State>` is better for open, extensible state machines.

**Alternatives in Rust:** Typestate pattern (encode state in the type, transitions return different types — checked at compile time, zero runtime overhead). State machine crates like `rust-fsm` or `statig`.

```rust
#[derive(Debug)]
enum TrafficLight { Red, Yellow, Green }

impl TrafficLight {
    fn next(self) -> TrafficLight {
        match self {
            TrafficLight::Red    => TrafficLight::Green,
            TrafficLight::Green  => TrafficLight::Yellow,
            TrafficLight::Yellow => TrafficLight::Red,
        }
    }

    fn duration_seconds(&self) -> u32 {
        match self {
            TrafficLight::Red    => 60,
            TrafficLight::Green  => 45,
            TrafficLight::Yellow => 5,
        }
    }

    fn can_go(&self) -> bool { matches!(self, TrafficLight::Green) }
}

let mut light = TrafficLight::Red;
for _ in 0..4 {
    println!("{:?} — {}s (go: {})", light, light.duration_seconds(), light.can_go());
    light = light.next();
}
```

---

### 21. Strategy

**Intent:** Define a family of algorithms, encapsulate each one, and make them interchangeable.

**Rust ownership angle:** In Rust, closures *are* strategies. `Box<dyn Fn(Input) -> Output>` holds any callable. For strategies that need associated state or multiple methods, define a `trait Strategy`. The choice between closures and trait objects depends on whether you need multiple methods (trait), associated state without capture (trait), or a single operation (closure).

**Rust vs. OOP:** OOP Strategy requires a class hierarchy and a context object that holds a reference to the current strategy. Rust collapses this: a generic function parameter `fn sort<S: SortStrategy>(data: &mut [i32], strategy: S)` inlines the strategy at compile time. No context class needed. Closures make one-off strategies trivial.

**When to use:** Sorting/filtering with pluggable comparators, payment processing with multiple providers, compression algorithm selection, validation rule sets.

**Alternatives in Rust:** Function pointers (`fn(T) -> U`) for simple, non-capturing strategies. Generic type parameters for compile-time strategy selection. Closures for inline strategies.

```rust
// Strategy as a trait (for strategies with state or multiple methods)
trait PricingStrategy {
    fn calculate(&self, base_price: f64, quantity: u32) -> f64;
    fn name(&self) -> &str;
}

struct RegularPrice;
impl PricingStrategy for RegularPrice {
    fn calculate(&self, base: f64, qty: u32) -> f64 { base * qty as f64 }
    fn name(&self) -> &str { "Regular" }
}

struct BulkDiscount { threshold: u32, discount: f64 }
impl PricingStrategy for BulkDiscount {
    fn calculate(&self, base: f64, qty: u32) -> f64 {
        let total = base * qty as f64;
        if qty >= self.threshold { total * (1.0 - self.discount) } else { total }
    }
    fn name(&self) -> &str { "Bulk Discount" }
}

// Context — knows nothing about which strategy it uses
struct Order { items: u32, price_per_item: f64, strategy: Box<dyn PricingStrategy> }
impl Order {
    fn total(&self) -> f64 { self.strategy.calculate(self.price_per_item, self.items) }
}

let bulk = Order {
    items: 100, price_per_item: 9.99,
    strategy: Box::new(BulkDiscount { threshold: 50, discount: 0.15 }),
};
println!("{}: ${:.2}", bulk.strategy.name(), bulk.total()); // Bulk Discount: $849.15

// Strategy as a closure — even simpler for one-off cases
let apply_vat = |price: f64| price * 1.2;
println!("With VAT: ${:.2}", apply_vat(bulk.total()));
```

---

### 22. Template Method

**Intent:** Define the skeleton of an algorithm in a base class, deferring some steps to subclasses.

**Rust ownership angle:** Without inheritance, the "base class with abstract steps" becomes a trait with default method implementations. The template method is a provided (default) method; the steps are required methods that implementors override. Because Rust traits can have both required and provided methods, this pattern translates almost directly.

**Rust vs. OOP:** OOP Template Method relies on virtual dispatch to call overridden steps. Rust's traits dispatch through vtables when used as `dyn Trait`, or get monomorphized when used with generics. The key difference: in Rust you cannot accidentally break the template by overriding the `template_method` itself — you can only override required methods.

**When to use:** Data processing pipelines where the structure is fixed but the steps vary (parsers, report generators, game AI ticks). Build systems where the build steps are defined but implementation-specific.

**Alternatives in Rust:** Closures passed as arguments to a function that defines the structure. This is often simpler than defining a full trait.

```rust
trait DataMiner {
    // Required steps — implementors provide these
    fn extract(&self) -> Vec<String>;
    fn parse(&self, raw: Vec<String>) -> Vec<f64>;
    fn analyze(&self, data: Vec<f64>) -> String;

    // Template method — fixed structure, calls the steps
    fn mine(&self) -> String {
        let raw = self.extract();
        println!("Extracted {} records", raw.len());
        let parsed = self.parse(raw);
        println!("Parsed {} values", parsed.len());
        let result = self.analyze(parsed);
        println!("Analysis complete");
        result
    }
}

struct CsvMiner { path: String }
impl DataMiner for CsvMiner {
    fn extract(&self) -> Vec<String> {
        vec!["1.0,2.0".into(), "3.0,4.0".into()] // read CSV
    }
    fn parse(&self, raw: Vec<String>) -> Vec<f64> {
        raw.iter().flat_map(|line| {
            line.split(',').filter_map(|v| v.parse().ok())
        }).collect()
    }
    fn analyze(&self, data: Vec<f64>) -> String {
        let avg = data.iter().sum::<f64>() / data.len() as f64;
        format!("Average: {avg:.2}")
    }
}

let miner = CsvMiner { path: "data.csv".into() };
println!("{}", miner.mine()); // Average: 2.50
```

---

### 23. Visitor

**Intent:** Represent an operation to be performed on elements of an object structure. Visitor lets you define a new operation without changing the classes of the elements on which it operates.

**Rust ownership angle:** Visitor is the most changed pattern in Rust. For a *closed* set of types (known at compile time), `enum` + `match` fully replaces Visitor with zero overhead and exhaustiveness checking. For an *open* set of types (extensible, unknown at compile time), you need `Box<dyn Element>` with a `fn accept(&self, visitor: &mut dyn Visitor)` method — the double-dispatch dance from OOP. In Rust, the `enum` approach is almost always preferred.

**Rust vs. OOP:** OOP Visitor requires double dispatch (element calls visitor method for its type) because OOP languages can't pattern-match on runtime types. Rust's `match` on an `enum` *is* direct dispatch with exhaustiveness. The double-dispatch Visitor pattern is largely unnecessary for closed type sets in Rust.

**When to use the enum approach:** Compilers, evaluators, serializers, pretty-printers on a fixed AST. The compiler warns when you add a new AST node and forget to handle it in every visitor. **Use the trait-based approach** when the set of elements is open (plugins, user-extensible nodes) or when you need to add new elements without modifying existing visitors.

**Alternatives in Rust:** For serialization specifically, `serde` implements Visitor internally. For AST operations, `syn`'s `Visit` and `VisitMut` traits use the trait-based approach over Rust syntax trees.

```rust
// ── Enum-based Visitor (preferred for closed sets) ────────────────────────
#[derive(Debug)]
enum AstNode {
    Number(f64),
    BinOp { op: char, left: Box<AstNode>, right: Box<AstNode> },
    Var(String),
}

impl AstNode {
    // "Visitor" = a function that pattern-matches on the enum
    fn pretty_print(&self) -> String {
        match self {
            AstNode::Number(n)               => format!("{n}"),
            AstNode::Var(name)               => name.clone(),
            AstNode::BinOp { op, left, right } =>
                format!("({} {op} {})", left.pretty_print(), right.pretty_print()),
        }
    }

    fn collect_vars(&self) -> Vec<&str> {
        match self {
            AstNode::Number(_)               => vec![],
            AstNode::Var(name)               => vec![name.as_str()],
            AstNode::BinOp { left, right, .. } => {
                let mut v = left.collect_vars();
                v.extend(right.collect_vars());
                v
            }
        }
    }
}

// (x + 2) * y
let tree = AstNode::BinOp {
    op: '*',
    left: Box::new(AstNode::BinOp {
        op: '+',
        left:  Box::new(AstNode::Var("x".into())),
        right: Box::new(AstNode::Number(2.0)),
    }),
    right: Box::new(AstNode::Var("y".into())),
};

println!("AST: {}", tree.pretty_print()); // ((x + 2) * y)
println!("Vars: {:?}", tree.collect_vars()); // ["x", "y"]

// ── Trait-based Visitor (for open, extensible sets) ───────────────────────
trait Shape { fn accept(&self, v: &mut dyn ShapeVisitor); }
trait ShapeVisitor {
    fn visit_circle(&mut self, radius: f64);
    fn visit_rect(&mut self, w: f64, h: f64);
}

struct Circle(f64);
struct Rect(f64, f64);
impl Shape for Circle { fn accept(&self, v: &mut dyn ShapeVisitor) { v.visit_circle(self.0); } }
impl Shape for Rect   { fn accept(&self, v: &mut dyn ShapeVisitor) { v.visit_rect(self.0, self.1); } }

struct AreaCalculator { total: f64 }
impl ShapeVisitor for AreaCalculator {
    fn visit_circle(&mut self, r: f64) { self.total += std::f64::consts::PI * r * r; }
    fn visit_rect(&mut self, w: f64, h: f64) { self.total += w * h; }
}

let shapes: Vec<Box<dyn Shape>> = vec![Box::new(Circle(5.0)), Box::new(Rect(4.0, 6.0))];
let mut calc = AreaCalculator { total: 0.0 };
for shape in &shapes { shape.accept(&mut calc); }
println!("Total area: {:.2}", calc.total); // ~102.54
```

---

## Pattern Reference Summary

| Pattern | Category | Key Rust Mechanism | OOP Pattern Needed? |
|---|---|---|---|
| Abstract Factory | Creational | Trait + associated types | Simplified |
| Builder | Creational | Consuming `self`, method chaining | Improved |
| Factory Method | Creational | Trait methods, `impl` blocks | Simplified |
| Prototype | Creational | `Clone` / `#[derive(Clone)]` | Built-in |
| Singleton | Creational | `OnceLock<T>`, `LazyLock<T>` | More complex |
| Adapter | Structural | Trait impl, `From`/`Into` | Same |
| Bridge | Structural | Trait objects, generics | Same |
| Composite | Structural | `Box<dyn>`, enum trees | Same |
| Decorator | Structural | `Box<dyn>` ownership chain | Improved |
| Facade | Structural | Modules, visibility | Same |
| Flyweight | Structural | `Arc<T>`, `Rc<T>` | Built-in |
| Proxy | Structural | `Deref`, `Box<dyn>` | Built-in (smart ptrs) |
| Chain of Resp. | Behavioral | `Vec<Box<dyn>>`, Option links | Simplified |
| Command | Behavioral | `Box<dyn Fn>`, `FnOnce` | Simplified |
| Interpreter | Behavioral | `enum` + `match` | Improved |
| Iterator | Behavioral | `std::iter::Iterator` | Built-in |
| Mediator | Behavioral | ID maps, channels | More complex |
| Memento | Behavioral | `Clone`, module privacy | Same |
| Observer | Behavioral | `Vec<Box<dyn>>`, channels | Same |
| State | Behavioral | `enum` variants, typestate | Improved |
| Strategy | Behavioral | Closures, `Box<dyn Fn>` | Simplified |
| Template Method | Behavioral | Trait default methods | Same |
| Visitor | Behavioral | `enum` + `match` / double dispatch | Simplified (enum) |

---

## Further Reading

- **The Rust Programming Language** — chapters on traits, generics, and smart pointers
- **Rust Design Patterns** (online book) — `https://rust-unofficial.github.io/patterns/`
- **Programming Rust** (O'Reilly) — deep coverage of ownership and idiomatic Rust
- **Design Patterns: Elements of Reusable Object-Oriented Software** (GoF) — the original reference
- **Refactoring.Guru** — visual explanations of all 23 patterns with multi-language examples
