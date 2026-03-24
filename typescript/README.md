# Design Patterns in TypeScript

A comprehensive guide to all 23 Gang of Four (GoF) design patterns implemented in TypeScript. This guide covers the intent, problem, TypeScript-specific approach, key language features, guidance on usage, and illustrative code snippets for every pattern.

---

## Why TypeScript for Design Patterns?

TypeScript brings static typing, interfaces, generics, access modifiers, decorators, and rich type inference to JavaScript — making it an excellent language for expressing classical design patterns clearly and safely. Patterns that rely on contracts (interfaces, abstract classes) are far more explicit in TypeScript than in plain JavaScript, and the compiler enforces structural correctness at build time rather than at runtime.

Key TypeScript features leveraged throughout these patterns:

- **Interfaces & Abstract classes** — define contracts without implementation
- **Generics** — write reusable, type-safe components (`<T>`, `<K, V>`)
- **Union & Intersection types** — model complex type relationships (`A | B`, `A & B`)
- **Type guards** — narrow types at runtime safely (`instanceof`, `typeof`, custom guards)
- **Access modifiers** — enforce encapsulation (`private`, `protected`, `readonly`)
- **Decorators** — meta-programming for cross-cutting concerns
- **Mapped & Conditional types** — transform and derive types at the type level
- **Literal types & `as const`** — precise value-level typing
- **Optional chaining & nullish coalescing** — safe property access patterns

---

## Table of Contents

- [Creational Patterns](#creational-patterns)
  - [Singleton](#1-singleton)
  - [Factory Method](#2-factory-method)
  - [Abstract Factory](#3-abstract-factory)
  - [Builder](#4-builder)
  - [Prototype](#5-prototype)
- [Structural Patterns](#structural-patterns)
  - [Adapter](#6-adapter)
  - [Bridge](#7-bridge)
  - [Composite](#8-composite)
  - [Decorator](#9-decorator)
  - [Facade](#10-facade)
  - [Flyweight](#11-flyweight)
  - [Proxy](#12-proxy)
- [Behavioral Patterns](#behavioral-patterns)
  - [Chain of Responsibility](#13-chain-of-responsibility)
  - [Command](#14-command)
  - [Iterator](#15-iterator)
  - [Mediator](#16-mediator)
  - [Memento](#17-memento)
  - [Observer](#18-observer)
  - [State](#19-state)
  - [Strategy](#20-strategy)
  - [Template Method](#21-template-method)
  - [Visitor](#22-visitor)
  - [Interpreter](#23-interpreter)
- [Summary & Comparison Table](#summary--comparison-table)

---

## Creational Patterns

Creational patterns deal with object creation mechanisms. They abstract the instantiation process, making systems independent of how objects are created, composed, and represented.

---

### 1. Singleton

**Intent:** Ensure a class has only one instance and provide a global access point to it.

**Problem it solves:** Some resources — database connection pools, configuration managers, logging services, event buses — must exist as exactly one instance throughout the application lifecycle. Without Singleton, client code might inadvertently create multiple instances, leading to inconsistent state, wasted resources, or race conditions.

**TypeScript-specific approach:** Use a `private` constructor combined with a `private static` instance field. The `static getInstance()` method is the sole access point. TypeScript's access modifiers enforce this at compile time, unlike plain JavaScript where `new` can always be called. For module-level singletons, TypeScript's module system (one module = one instance per process) is often the simplest approach.

**Key TypeScript features:** `private` constructor, `static` fields/methods, `readonly` on the instance type.

**When to use:**
- Shared configuration or settings object
- Connection pools or resource managers
- Global event buses or caches
- Logging services

**When NOT to use:**
- When you need testability (singletons make unit testing hard — prefer dependency injection)
- When the "one instance" rule is not truly global (e.g., one per user session — use a factory instead)
- When it hides dependencies, making code less transparent

```typescript
class ConfigManager {
  private static instance: ConfigManager;
  private config: Record<string, string> = {};

  private constructor() {}

  static getInstance(): ConfigManager {
    if (!ConfigManager.instance) {
      ConfigManager.instance = new ConfigManager();
    }
    return ConfigManager.instance;
  }

  get(key: string): string | undefined {
    return this.config[key];
  }

  set(key: string, value: string): void {
    this.config[key] = value;
  }
}

const cfg1 = ConfigManager.getInstance();
const cfg2 = ConfigManager.getInstance();
console.log(cfg1 === cfg2); // true
```

---

### 2. Factory Method

**Intent:** Define an interface for creating an object, but let subclasses decide which class to instantiate.

**Problem it solves:** A class needs to create objects but doesn't know the exact type ahead of time. Hard-coding `new ConcreteProduct()` couples the creator to the product, making it impossible to vary the product without changing the creator. The Factory Method decouples the two by delegating creation to subclasses.

**TypeScript-specific approach:** Define a `Creator` abstract class with an abstract `createProduct(): Product` factory method. Concrete creators override this method and return concrete products. TypeScript interfaces describe the product contract precisely, and the return type annotation enforces that subclasses return compatible types. Alternatively, function-based factories using generics and conditional types work well for simpler cases.

**Key TypeScript features:** Abstract classes and methods, interfaces for product contracts, return type covariance.

**When to use:**
- When a class can't anticipate the type of objects it must create
- When subclasses should control what gets created (e.g., different transport layers: HTTP, WebSocket, gRPC)
- When you want to provide a hook for extensibility in a framework

**When NOT to use:**
- When the product type is fixed and will never vary — a plain constructor is simpler
- When there is only one concrete product — the abstraction adds unnecessary indirection
- When using a DI container that already handles creation

```typescript
interface Logger {
  log(message: string): void;
}

class ConsoleLogger implements Logger {
  log(message: string): void { console.log(`[Console] ${message}`); }
}

class FileLogger implements Logger {
  log(message: string): void { console.log(`[File] ${message}`); }
}

abstract class Application {
  abstract createLogger(): Logger;

  run(): void {
    const logger = this.createLogger();
    logger.log("Application started");
  }
}

class DevelopmentApp extends Application {
  createLogger(): Logger { return new ConsoleLogger(); }
}

class ProductionApp extends Application {
  createLogger(): Logger { return new FileLogger(); }
}

const app: Application = new ProductionApp();
app.run(); // [File] Application started
```

---

### 3. Abstract Factory

**Intent:** Provide an interface for creating families of related or dependent objects without specifying their concrete classes.

**Problem it solves:** When a system must be independent of how its products are created, composed, and represented, and when it needs to work with multiple families of products (e.g., light theme vs. dark theme UI components, AWS vs. Azure cloud resources). The Abstract Factory ensures that products from the same family are always used together.

**TypeScript-specific approach:** Define interfaces for each product type and one interface for the factory itself. TypeScript's structural typing means any object that satisfies the factory interface shape qualifies — no inheritance required. This makes it easy to swap entire families by swapping a single factory object. Generic abstract factories (`AbstractFactory<T extends ProductFamily>`) can further reduce boilerplate.

**Key TypeScript features:** Interfaces for both products and factory, structural typing, generics for flexible factory constraints.

**When to use:**
- When the system needs to be configured with one of multiple families of products
- When you want to enforce that products from the same family are used together
- Theme/skin systems, cross-platform UI toolkits, multi-cloud infrastructure

**When NOT to use:**
- When new product types need to be added frequently (every addition requires updating all factory interfaces and implementations)
- When only one product variant exists — Factory Method is sufficient

```typescript
interface Button { render(): void; }
interface Checkbox { check(): void; }

interface UIFactory {
  createButton(): Button;
  createCheckbox(): Checkbox;
}

class DarkButton implements Button {
  render(): void { console.log("Dark button"); }
}
class DarkCheckbox implements Checkbox {
  check(): void { console.log("Dark checkbox"); }
}

class LightButton implements Button {
  render(): void { console.log("Light button"); }
}
class LightCheckbox implements Checkbox {
  check(): void { console.log("Light checkbox"); }
}

class DarkThemeFactory implements UIFactory {
  createButton(): Button { return new DarkButton(); }
  createCheckbox(): Checkbox { return new DarkCheckbox(); }
}

class LightThemeFactory implements UIFactory {
  createButton(): Button { return new LightButton(); }
  createCheckbox(): Checkbox { return new LightCheckbox(); }
}

function buildUI(factory: UIFactory): void {
  factory.createButton().render();
  factory.createCheckbox().check();
}

buildUI(new DarkThemeFactory());
// Dark button
// Dark checkbox
```

---

### 4. Builder

**Intent:** Separate the construction of a complex object from its representation, allowing the same construction process to create different representations.

**Problem it solves:** Constructors with many parameters (the "telescoping constructor" anti-pattern) become unwieldy and error-prone. When optional parameters grow, callers must pass `undefined` or remember parameter order. Builder provides a step-by-step construction API where only the steps needed are called, and the final `build()` assembles the object.

**TypeScript-specific approach:** A `Builder` class holds the object under construction as a mutable field and exposes fluent setter methods that each return `this`, enabling method chaining. TypeScript's return type `this` (polymorphic `this`) is crucial: subclasses of the builder automatically inherit the correct return type, preserving the fluent API through inheritance. Readonly fields on the built product enforce immutability post-construction.

**Key TypeScript features:** Polymorphic `this` return type, `readonly` on the product, optional fields with `?`, method chaining patterns.

**When to use:**
- Constructing complex objects with many optional parameters (HTTP requests, SQL queries, configuration objects)
- When the same construction process should yield different representations
- When you need fine-grained control over the construction process

**When NOT to use:**
- When the object is simple with few fields — a plain object literal or constructor is clearer
- When all fields are required — a constructor with named parameters (or an options object) is simpler
- When immutability is not required and the object can be configured post-construction

```typescript
interface QueryConfig {
  readonly table: string;
  readonly conditions: string[];
  readonly limit?: number;
  readonly orderBy?: string;
}

class QueryBuilder {
  private config: Partial<QueryConfig> & { conditions: string[] } = {
    conditions: [],
  };

  from(table: string): this {
    this.config.table = table;
    return this;
  }

  where(condition: string): this {
    this.config.conditions.push(condition);
    return this;
  }

  limit(n: number): this {
    this.config.limit = n;
    return this;
  }

  orderBy(field: string): this {
    this.config.orderBy = field;
    return this;
  }

  build(): QueryConfig {
    if (!this.config.table) throw new Error("Table is required");
    return { ...this.config } as QueryConfig;
  }
}

const query = new QueryBuilder()
  .from("users")
  .where("age > 18")
  .where("active = true")
  .limit(10)
  .orderBy("name")
  .build();
```

---

### 5. Prototype

**Intent:** Specify the kinds of objects to create using a prototypical instance, and create new objects by copying (cloning) this prototype.

**Problem it solves:** Object creation can be expensive (involving database calls, complex initialization, or heavy computation). When you need many similar objects that differ only slightly from one another, cloning an existing instance is cheaper than creating from scratch. The Prototype pattern also avoids coupling the client to the concrete class being cloned.

**TypeScript-specific approach:** Define a `Cloneable` interface with a `clone(): this` method. The polymorphic `this` return type ensures that cloning a subclass returns the subclass type, not the base type. For deep cloning of nested objects, `structuredClone()` (available in modern runtimes) or manual recursive copying is needed. TypeScript doesn't have built-in clone semantics, so the pattern is explicit.

**Key TypeScript features:** `Cloneable` interface, polymorphic `this`, `structuredClone` for deep copies, `readonly` fields on prototype templates.

**When to use:**
- When object creation is expensive and similar instances are needed frequently
- When you want to keep the number of classes small (avoid subclass explosion)
- Undo/redo systems, game object templates, document templates

**When NOT to use:**
- When objects have no complex state worth cloning (simple `new` is clearer)
- When circular references make cloning complex and error-prone
- When shared state between clone and original is desirable (then a reference, not a clone, is appropriate)

```typescript
interface Cloneable<T> {
  clone(): T;
}

class Shape implements Cloneable<Shape> {
  constructor(
    public color: string,
    public x: number,
    public y: number,
    private tags: string[]
  ) {}

  clone(): Shape {
    return new Shape(this.color, this.x, this.y, [...this.tags]);
  }

  moveTo(x: number, y: number): this {
    this.x = x;
    this.y = y;
    return this;
  }
}

const template = new Shape("red", 0, 0, ["ui", "icon"]);
const copy1 = template.clone().moveTo(10, 20);
const copy2 = template.clone().moveTo(30, 40);
// template is unaffected; copy1 and copy2 are independent
```

---

## Structural Patterns

Structural patterns explain how to assemble objects and classes into larger structures while keeping these structures flexible and efficient.

---

### 6. Adapter

**Intent:** Convert the interface of a class into another interface clients expect, enabling incompatible interfaces to work together.

**Problem it solves:** You have an existing class (or third-party library) with a useful implementation but an interface that doesn't match what your client code expects. Modifying the existing class is risky (breaks other users) or impossible (third-party). The Adapter wraps the existing class and translates calls.

**TypeScript-specific approach:** TypeScript's structural typing makes Adapter particularly natural: the Adapter class implements the `Target` interface (what the client expects) and holds a reference to the `Adaptee`. Since TypeScript checks shape, not identity, the adapter just needs to expose the right method signatures. Class adapters (via multiple inheritance) are not available in TypeScript, but object adapters using composition are idiomatic. Interface adapters using mapped types can auto-adapt shapes.

**Key TypeScript features:** Structural typing (duck typing), interface implementation, composition over inheritance, mapped types for shape transformation.

**When to use:**
- Integrating third-party libraries that have different APIs than your codebase expects
- When you want to reuse existing code that doesn't match required interfaces
- Migrating legacy systems incrementally

**When NOT to use:**
- When you can simply refactor the original class (if you control it and it has no other clients)
- When the impedance mismatch is so deep that adaptation becomes more code than the original
- Overusing adapters as a band-aid for poor initial API design

```typescript
// Third-party weather service with incompatible interface
class LegacyWeatherApi {
  getTemperatureFahrenheit(city: string): number {
    return 98.6; // imagine a real lookup
  }
}

// Interface our application expects
interface WeatherService {
  getTemperatureCelsius(city: string): number;
}

class WeatherAdapter implements WeatherService {
  constructor(private legacy: LegacyWeatherApi) {}

  getTemperatureCelsius(city: string): number {
    const f = this.legacy.getTemperatureFahrenheit(city);
    return (f - 32) * (5 / 9);
  }
}

const adapter: WeatherService = new WeatherAdapter(new LegacyWeatherApi());
console.log(adapter.getTemperatureCelsius("NYC")); // 37
```

---

### 7. Bridge

**Intent:** Decouple an abstraction from its implementation so that the two can vary independently.

**Problem it solves:** Without Bridge, extending both the abstraction and its implementation through inheritance creates an exponential class explosion. For example, if you have `Shape` (Circle, Square) and `Renderer` (Vector, Raster), naive inheritance produces `VectorCircle`, `RasterCircle`, `VectorSquare`, `RasterSquare` — 4 classes for 2x2 dimensions, scaling poorly.

**TypeScript-specific approach:** Define a `Implementor` interface for the implementation dimension and an `Abstraction` class that holds a reference to it (composition). The `Abstraction` and `RefinedAbstraction` classes delegate to the implementor. TypeScript interfaces make the implementor contract explicit and checked. Dependency injection of the implementor into the abstraction's constructor makes Bridge and DI work naturally together.

**Key TypeScript features:** Interface for implementor contract, constructor injection, composition, `readonly` reference to implementor.

**When to use:**
- When you want to avoid a permanent binding between abstraction and implementation
- When both abstraction and implementation should be extensible via subclassing
- When implementation details should be hidden from client code (e.g., platform-specific rendering, database drivers)

**When NOT to use:**
- When the abstraction has only one implementation (adds unnecessary indirection)
- When the implementation doesn't need to change at runtime or across subclasses

```typescript
interface Renderer {
  renderCircle(radius: number): void;
}

class VectorRenderer implements Renderer {
  renderCircle(radius: number): void {
    console.log(`Drawing vector circle with radius ${radius}`);
  }
}

class RasterRenderer implements Renderer {
  renderCircle(radius: number): void {
    console.log(`Drawing raster circle with radius ${radius}`);
  }
}

abstract class Shape {
  constructor(protected renderer: Renderer) {}
  abstract draw(): void;
}

class Circle extends Shape {
  constructor(renderer: Renderer, private radius: number) {
    super(renderer);
  }
  draw(): void {
    this.renderer.renderCircle(this.radius);
  }
}

const circle = new Circle(new VectorRenderer(), 5);
circle.draw(); // Drawing vector circle with radius 5
```

---

### 8. Composite

**Intent:** Compose objects into tree structures to represent part-whole hierarchies, letting clients treat individual objects and compositions uniformly.

**Problem it solves:** When building tree-like structures (file systems, UI component trees, org charts, expression trees), client code must distinguish between leaf nodes and composite nodes, leading to repetitive `if/else` or `instanceof` checks. Composite eliminates this by giving both leaves and containers the same interface.

**TypeScript-specific approach:** Define a `Component` interface with operations applicable to both leaves and composites. `Leaf` implements the interface with no children. `Composite` implements it and also manages a collection of child `Component`s. TypeScript's discriminated unions can replace class hierarchies for simple cases: `type FileSystemNode = File | Directory`. The compiler exhaustively checks all union members in `switch` statements.

**Key TypeScript features:** Shared interface for leaves and composites, discriminated unions as an alternative, `Array<Component>` for child management, recursive type definitions.

**When to use:**
- File system hierarchies, UI component trees, menu systems
- When clients should ignore the difference between compositions of objects and individual objects
- When the structure is inherently recursive (trees)

**When NOT to use:**
- When the tree depth is fixed and shallow — a flat interface is simpler
- When leaves and composites have fundamentally different operations that don't make sense to unify
- When over-generalization reduces type safety (e.g., forcing `add(child)` on leaves that don't have children)

```typescript
interface FileSystemNode {
  name: string;
  size(): number;
  display(indent?: number): void;
}

class File implements FileSystemNode {
  constructor(public name: string, private fileSize: number) {}
  size(): number { return this.fileSize; }
  display(indent = 0): void {
    console.log(`${"  ".repeat(indent)}📄 ${this.name} (${this.fileSize}B)`);
  }
}

class Directory implements FileSystemNode {
  private children: FileSystemNode[] = [];
  constructor(public name: string) {}

  add(node: FileSystemNode): void { this.children.push(node); }
  size(): number { return this.children.reduce((sum, c) => sum + c.size(), 0); }
  display(indent = 0): void {
    console.log(`${"  ".repeat(indent)}📁 ${this.name}/`);
    this.children.forEach(c => c.display(indent + 1));
  }
}

const root = new Directory("root");
const src = new Directory("src");
src.add(new File("index.ts", 512));
src.add(new File("utils.ts", 256));
root.add(src);
root.add(new File("README.md", 128));
root.display();
root.size(); // 896
```

---

### 9. Decorator

**Intent:** Attach additional responsibilities to an object dynamically, providing a flexible alternative to subclassing for extending functionality.

**Problem it solves:** Subclassing for every combination of features leads to class explosion. If you have `Coffee` and want to optionally add `Milk`, `Sugar`, and `Vanilla`, you'd need `MilkCoffee`, `SugarCoffee`, `VanillaCoffee`, `MilkSugarCoffee`, etc. Decorators compose feature additions at runtime without extra classes.

**TypeScript-specific approach:** Two approaches exist in TypeScript. The classical GoF approach uses a `Component` interface, a base `ConcreteComponent`, and `Decorator` classes that wrap components and delegate. The language-level TypeScript/JavaScript decorator syntax (`@decorator`) works on classes, methods, properties, and parameters at the meta-programming level. Both are valid — the GoF approach for behavioral composition, language decorators for cross-cutting concerns like logging, validation, and serialization.

**Key TypeScript features:** `Component` interface for uniform wrapping, language decorator syntax (`experimentalDecorators`), closure-based function decorators, `Proxy` object for transparent decoration.

**When to use:**
- Adding behaviors to objects without affecting other objects of the same class
- When subclassing is impractical due to combinatorial explosion
- Cross-cutting concerns: logging, caching, validation, rate limiting, authentication
- Middleware pipelines

**When NOT to use:**
- When the order of decorator application matters in non-obvious ways (hard to debug)
- When you only need one combination of features (just subclass)
- When many decorators on the same object create deeply nested call stacks that are hard to trace

```typescript
interface TextProcessor {
  process(text: string): string;
}

class PlainText implements TextProcessor {
  process(text: string): string { return text; }
}

class TrimDecorator implements TextProcessor {
  constructor(private wrapped: TextProcessor) {}
  process(text: string): string { return this.wrapped.process(text).trim(); }
}

class UpperCaseDecorator implements TextProcessor {
  constructor(private wrapped: TextProcessor) {}
  process(text: string): string { return this.wrapped.process(text).toUpperCase(); }
}

class PrefixDecorator implements TextProcessor {
  constructor(private wrapped: TextProcessor, private prefix: string) {}
  process(text: string): string {
    return `${this.prefix}${this.wrapped.process(text)}`;
  }
}

const processor = new PrefixDecorator(
  new UpperCaseDecorator(
    new TrimDecorator(new PlainText())
  ),
  ">> "
);

console.log(processor.process("  hello world  "));
// >> HELLO WORLD
```

---

### 10. Facade

**Intent:** Provide a simplified interface to a complex subsystem, hiding its complexity behind a unified API.

**Problem it solves:** Complex subsystems (video encoding pipelines, ORM layers, payment gateways) expose many classes and methods that clients must coordinate correctly. This coupling means client code breaks when subsystem internals change. A Facade provides a higher-level interface so clients do not need to know the details.

**TypeScript-specific approach:** Create a `Facade` class that composes multiple subsystem objects and exposes simple, task-oriented methods. TypeScript's `private` modifier ensures subsystem classes are hidden inside the facade and not accessible from outside. Interfaces for the facade allow swapping implementations or mocking in tests. The facade can also enforce a workflow order (steps A must precede step B) that subsystems themselves cannot enforce.

**Key TypeScript features:** Composition of subsystem objects, `private` encapsulation, interface to allow mocking, optional `readonly` on subsystem references.

**When to use:**
- Providing a simple interface to a complex library, framework, or subsystem
- Layered architectures (e.g., a `VideoConverter` facade over codec, encoder, and format classes)
- When you want to decouple client code from subsystem evolution

**When NOT to use:**
- When clients legitimately need fine-grained control over the subsystem (don't over-simplify)
- When the facade becomes a "god object" by accumulating too many responsibilities
- When the added layer of indirection provides no simplification benefit

```typescript
class AudioDecoder {
  decode(file: string): string { return `audio from ${file}`; }
}
class VideoDecoder {
  decode(file: string): string { return `video from ${file}`; }
}
class Encoder {
  encode(audio: string, video: string, format: string): string {
    return `encoded(${audio}, ${video}) as ${format}`;
  }
}

// Facade
class VideoConverter {
  private audio = new AudioDecoder();
  private video = new VideoDecoder();
  private encoder = new Encoder();

  convert(file: string, targetFormat: string): string {
    const audio = this.audio.decode(file);
    const video = this.video.decode(file);
    return this.encoder.encode(audio, video, targetFormat);
  }
}

const converter = new VideoConverter();
console.log(converter.convert("movie.avi", "mp4"));
// encoded(audio from movie.avi, video from movie.avi) as mp4
```

---

### 11. Flyweight

**Intent:** Use sharing to efficiently support a large number of fine-grained objects by externalizing state that can be shared.

**Problem it solves:** Creating millions of objects that share most of their state wastes memory. A text editor rendering millions of characters, or a game engine with thousands of particles, cannot afford a full object per entity if each object stores redundant data (font, color, texture). Flyweight splits object state into intrinsic (shared, immutable) and extrinsic (context-dependent, caller-supplied).

**TypeScript-specific approach:** A `FlyweightFactory` uses a `Map<string, Flyweight>` as a cache keyed by intrinsic state. TypeScript's `Map` with strong key/value types prevents incorrect cache lookups. The `Flyweight` class stores only intrinsic state as `readonly` fields, and its operations accept extrinsic state as parameters. `Object.freeze()` or `as const` can reinforce immutability of the intrinsic data.

**Key TypeScript features:** `Map<K, V>` for the flyweight cache, `readonly` on intrinsic state, parameter types for extrinsic state, `Record<string, V>` as an alternative cache type.

**When to use:**
- When an application uses a large number of objects that cause high memory usage
- Most object state can be made extrinsic (position, context)
- When objects are expensive to create and their intrinsic state is repeated across instances
- Game engines, text renderers, particle systems, tile maps

**When NOT to use:**
- When the number of objects is small and memory is not a concern
- When most state is extrinsic — the pattern adds complexity without saving memory
- When the shared objects need to be mutated (Flyweight requires immutable intrinsic state)

```typescript
interface GlyphStyle {
  readonly font: string;
  readonly size: number;
  readonly color: string;
}

class Glyph {
  constructor(public readonly style: GlyphStyle) {}

  render(char: string, x: number, y: number): void {
    console.log(`Render '${char}' at (${x},${y}) [${this.style.font}/${this.style.size}/${this.style.color}]`);
  }
}

class GlyphFactory {
  private cache = new Map<string, Glyph>();

  getGlyph(style: GlyphStyle): Glyph {
    const key = `${style.font}|${style.size}|${style.color}`;
    if (!this.cache.has(key)) {
      this.cache.set(key, new Glyph(style));
    }
    return this.cache.get(key)!;
  }

  getCacheSize(): number { return this.cache.size; }
}

const factory = new GlyphFactory();
const style = { font: "Arial", size: 12, color: "black" };

// Render 10,000 characters — only one Glyph object created
for (let i = 0; i < 10000; i++) {
  factory.getGlyph(style).render("A", i, 0);
}
console.log(factory.getCacheSize()); // 1
```

---

### 12. Proxy

**Intent:** Provide a surrogate or placeholder for another object to control access to it.

**Problem it solves:** Clients may need to access objects that are expensive to create (lazy initialization), live remotely (network calls), require access control (security proxy), or should log access (logging proxy). The proxy stands in for the real object and adds the required behavior transparently.

**TypeScript-specific approach:** Three approaches work in TypeScript. The classic approach: implement the same `Subject` interface as the real object, hold a reference to it, and intercept calls. The ES6 `Proxy` object: wrap any object with `new Proxy(target, handler)` for dynamic interception without a fixed interface. TypeScript's `ProxyHandler<T>` generic type provides full type checking of the handler. The Proxy object approach is far more powerful for cross-cutting concerns since it intercepts all property accesses.

**Key TypeScript features:** Interface implementation for classical proxy, `Proxy` + `ProxyHandler<T>` for dynamic proxies, generics for type-safe proxy wrapping, `Reflect` API for forwarding calls.

**When to use:**
- Lazy initialization of heavy resources (virtual proxy)
- Access control and authorization (protection proxy)
- Caching results of expensive operations (caching proxy)
- Logging, metrics, or auditing (logging proxy)
- Remote object access with local representation (remote proxy)

**When NOT to use:**
- When the added layer causes unacceptable latency
- When the target interface is unstable and the proxy becomes hard to keep in sync
- When the proxy introduces subtle behavioral differences that confuse clients

```typescript
interface DataService {
  fetchUser(id: number): Promise<{ id: number; name: string }>;
}

class RealDataService implements DataService {
  async fetchUser(id: number) {
    console.log(`Fetching user ${id} from DB...`);
    return { id, name: `User${id}` };
  }
}

class CachingDataServiceProxy implements DataService {
  private cache = new Map<number, { id: number; name: string }>();
  constructor(private real: DataService) {}

  async fetchUser(id: number) {
    if (this.cache.has(id)) {
      console.log(`Cache hit for user ${id}`);
      return this.cache.get(id)!;
    }
    const user = await this.real.fetchUser(id);
    this.cache.set(id, user);
    return user;
  }
}

const service: DataService = new CachingDataServiceProxy(new RealDataService());
await service.fetchUser(1); // Fetching user 1 from DB...
await service.fetchUser(1); // Cache hit for user 1
```

---

## Behavioral Patterns

Behavioral patterns are concerned with algorithms and the assignment of responsibilities between objects.

---

### 13. Chain of Responsibility

**Intent:** Pass a request along a chain of handlers, where each handler decides either to process the request or to pass it to the next handler in the chain.

**Problem it solves:** When more than one object may handle a request, and the handler is not known a priori, coupling the sender to a specific receiver is inflexible. The chain lets you compose handling pipelines without the sender knowing which handler will ultimately process the request. Think: middleware, event bubbling, approval workflows, log filters.

**TypeScript-specific approach:** Define a `Handler<T>` interface with `setNext(handler: Handler<T>): Handler<T>` and `handle(request: T): Result | null`. The `setNext` returning `Handler<T>` enables fluent chain construction: `h1.setNext(h2).setNext(h3)`. An `AbstractHandler` base class provides the linking logic so concrete handlers only implement `handle()`. TypeScript generics make the request and result types explicit.

**Key TypeScript features:** Generics for request/result types, fluent interface via `setNext` return type, `abstract` base class for linking logic, optional chaining for null-safe chain traversal.

**When to use:**
- When more than one handler may process a request and the handler isn't known statically
- Middleware pipelines (HTTP servers, event processing)
- Approval workflows (manager → director → VP)
- Logging with level filtering
- Event bubbling in UI frameworks

**When NOT to use:**
- When every request must be handled — chain can silently drop requests
- When the chain is always the same and only one handler processes — use Strategy instead
- When deep chains create performance concerns or stack overflows

```typescript
interface Handler {
  setNext(handler: Handler): Handler;
  handle(amount: number): string | null;
}

abstract class ApprovalHandler implements Handler {
  private next: Handler | null = null;

  setNext(handler: Handler): Handler {
    this.next = handler;
    return handler;
  }

  protected passToNext(amount: number): string | null {
    return this.next?.handle(amount) ?? null;
  }

  abstract handle(amount: number): string | null;
}

class Manager extends ApprovalHandler {
  handle(amount: number): string | null {
    if (amount <= 1000) return `Manager approved $${amount}`;
    return this.passToNext(amount);
  }
}

class Director extends ApprovalHandler {
  handle(amount: number): string | null {
    if (amount <= 10000) return `Director approved $${amount}`;
    return this.passToNext(amount);
  }
}

class VP extends ApprovalHandler {
  handle(amount: number): string | null {
    return `VP approved $${amount}`;
  }
}

const manager = new Manager();
manager.setNext(new Director()).setNext(new VP());

console.log(manager.handle(500));    // Manager approved $500
console.log(manager.handle(5000));   // Director approved $5000
console.log(manager.handle(50000));  // VP approved $50000
```

---

### 14. Command

**Intent:** Encapsulate a request as an object, thereby allowing parameterization, queuing, logging, and undoable operations.

**Problem it solves:** Tightly coupling the invoker (button, menu item) to the receiver (document, service) makes it impossible to vary, queue, log, or undo operations. Encapsulating requests as objects decouples who invokes an operation from who performs it, enables serialization, and supports undo/redo histories.

**TypeScript-specific approach:** Define a `Command` interface with `execute(): void` and optionally `undo(): void`. Concrete commands capture the receiver and parameters at construction time (closure over state). A `CommandHistory` stack enables undo. TypeScript makes the interface contract explicit. Function-based commands (`type Command = () => void`) work for simple cases where undo isn't needed. For complex undo, the class approach with state snapshots is cleaner.

**Key TypeScript features:** Interface with `execute`/`undo`, optional `undo` via `?`, class closures for receiver binding, array stack for history, discriminated union for command types.

**When to use:**
- Undo/redo functionality (text editors, drawing apps)
- Transaction queuing and scheduling
- Audit logging (log command objects, not just effects)
- Macro recording and replay
- Decoupling UI elements from business logic

**When NOT to use:**
- For simple one-shot operations that don't need queuing or undo
- When the overhead of wrapping every operation in a command object outweighs benefits
- When commands are too fine-grained, resulting in an overwhelming history stack

```typescript
interface Command {
  execute(): void;
  undo(): void;
}

class TextEditor {
  private text = "";
  getText(): string { return this.text; }
  insert(content: string): void { this.text += content; }
  delete(length: number): void { this.text = this.text.slice(0, -length); }
}

class InsertCommand implements Command {
  constructor(private editor: TextEditor, private content: string) {}
  execute(): void { this.editor.insert(this.content); }
  undo(): void { this.editor.delete(this.content.length); }
}

class CommandHistory {
  private history: Command[] = [];

  run(command: Command): void {
    command.execute();
    this.history.push(command);
  }

  undo(): void {
    this.history.pop()?.undo();
  }
}

const editor = new TextEditor();
const history = new CommandHistory();

history.run(new InsertCommand(editor, "Hello"));
history.run(new InsertCommand(editor, " World"));
console.log(editor.getText()); // Hello World
history.undo();
console.log(editor.getText()); // Hello
```

---

### 15. Iterator

**Intent:** Provide a way to sequentially access elements of a collection without exposing its underlying representation.

**Problem it solves:** Different collections (arrays, trees, graphs, lazy sequences) have different traversal mechanisms. Coupling client code to collection internals makes it impossible to swap collection types or add new traversal strategies without changing clients.

**TypeScript-specific approach:** TypeScript's built-in `Iterable<T>` and `Iterator<T>` interfaces (part of ES6) integrate directly with `for...of` loops and the spread operator. Implementing `[Symbol.iterator](): Iterator<T>` makes any class a first-class iterable. Generator functions (`function*`) dramatically simplify iterator implementation — the `yield` keyword produces values lazily. TypeScript types generators as `Generator<YieldType, ReturnType, NextType>`.

**Key TypeScript features:** `Iterable<T>`, `Iterator<T>`, `Symbol.iterator`, generator functions (`function*`), `yield`, `for...of` compatibility, lazy evaluation.

**When to use:**
- When you need to traverse a complex data structure without exposing internals
- Lazy/infinite sequences (Fibonacci, event streams, paginated APIs)
- Providing multiple traversal strategies over the same collection
- When collection type may change in the future

**When NOT to use:**
- For simple arrays where `array.forEach` or `for...of` is already sufficient
- When random access (`collection[i]`) is the primary access pattern — iteration adds overhead
- When the collection is always fully materialized and small

```typescript
class InfiniteRange implements Iterable<number> {
  constructor(private start: number, private step = 1) {}

  [Symbol.iterator](): Iterator<number> {
    let current = this.start;
    const step = this.step;
    return {
      next(): IteratorResult<number> {
        const value = current;
        current += step;
        return { value, done: false };
      }
    };
  }
}

// Generator-based alternative — much simpler:
function* fibonacci(): Generator<number> {
  let [a, b] = [0, 1];
  while (true) {
    yield a;
    [a, b] = [b, a + b];
  }
}

const fib = fibonacci();
const first10 = Array.from({ length: 10 }, () => fib.next().value);
console.log(first10); // [0, 1, 1, 2, 3, 5, 8, 13, 21, 34]
```

---

### 16. Mediator

**Intent:** Define an object that encapsulates how a set of objects interact, promoting loose coupling by keeping objects from referring to each other explicitly.

**Problem it solves:** When many objects communicate directly with each other, the system becomes tightly coupled and hard to change — modifying one component's interaction logic requires touching many others. The Mediator centralizes communication so components only talk to the mediator, not to each other.

**TypeScript-specific approach:** Define a `Mediator` interface with a `notify(sender: Component, event: string): void` method (or a more typed `emit`). Components hold a reference to the mediator and call it instead of calling siblings directly. TypeScript's discriminated unions or string literal types can make the event type explicit and exhaustively checked. For complex event-driven systems, typed event maps (`{ [K in keyof Events]: (payload: Events[K]) => void }`) provide full type safety.

**Key TypeScript features:** Interface for mediator contract, string literal union types for events, mapped types for typed event systems, bidirectional reference (mediator knows components, components know mediator).

**When to use:**
- Chat room / message broker scenarios
- UI form components with complex inter-dependencies (enabling/disabling fields based on other fields)
- Air traffic control patterns — many entities through one coordinator
- When you want to extract the communication logic from components into one place

**When NOT to use:**
- When only two components need to interact — a direct reference is simpler
- When the mediator itself becomes a "god object" with too much knowledge
- When event-driven publish/subscribe (Observer) is a better fit for one-to-many communication

```typescript
interface Mediator {
  notify(sender: string, event: string, data?: unknown): void;
}

class ChatRoom implements Mediator {
  private users = new Map<string, ChatUser>();

  register(user: ChatUser): void {
    this.users.set(user.name, user);
  }

  notify(sender: string, event: string, data?: unknown): void {
    if (event === "message") {
      this.users.forEach((user, name) => {
        if (name !== sender) user.receive(sender, data as string);
      });
    }
  }
}

class ChatUser {
  constructor(public name: string, private mediator: Mediator) {}

  send(message: string): void {
    console.log(`${this.name} sends: ${message}`);
    this.mediator.notify(this.name, "message", message);
  }

  receive(from: string, message: string): void {
    console.log(`${this.name} receives from ${from}: ${message}`);
  }
}

const room = new ChatRoom();
const alice = new ChatUser("Alice", room);
const bob = new ChatUser("Bob", room);
room.register(alice);
room.register(bob);
alice.send("Hello!");
// Alice sends: Hello!
// Bob receives from Alice: Hello!
```

---

### 17. Memento

**Intent:** Capture and externalize an object's internal state so that it can be restored later, without violating encapsulation.

**Problem it solves:** Undo/redo, snapshots, and checkpointing require saving an object's state at a point in time. But exposing internal state for saving violates encapsulation — other objects shouldn't depend on the originator's internal fields. Memento lets the originator produce and consume snapshots of its own state, keeping the state opaque to outsiders.

**TypeScript-specific approach:** The `Originator` creates `Memento` objects and restores from them. The `Caretaker` stores mementos without inspecting their internals. TypeScript's `private` fields and the lack of friend-class semantics mean Memento is typically implemented by making the memento class nested or by using a token object whose fields are only accessible to the originator. An alternative uses closures: the originator's `createMemento()` returns a restore function (closure) capturing the state, which the caretaker stores and invokes to restore — this naturally prevents external access.

**Key TypeScript features:** `private` for encapsulation, closure-based mementos, nested classes (inner class pattern), `readonly` on memento state, stack (`Array`) in the caretaker.

**When to use:**
- Undo/redo in editors, drawing apps, games
- Snapshots and rollback (database transactions, game save states)
- Temporal state debugging and replay
- Wizard/multi-step form where previous state must be restored

**When NOT to use:**
- When the state is large and frequent snapshotting is expensive (consider delta snapshots)
- When state includes references to external resources that can't meaningfully be captured
- When the originator has many clients and they all need independent undo stacks

```typescript
class EditorState {
  constructor(
    public readonly content: string,
    public readonly cursorPos: number
  ) {}
}

class Editor {
  private content = "";
  private cursorPos = 0;

  type(text: string): void {
    this.content += text;
    this.cursorPos += text.length;
  }

  save(): EditorState {
    return new EditorState(this.content, this.cursorPos);
  }

  restore(state: EditorState): void {
    this.content = state.content;
    this.cursorPos = state.cursorPos;
  }

  toString(): string {
    return `"${this.content}" (cursor: ${this.cursorPos})`;
  }
}

class History {
  private states: EditorState[] = [];
  push(state: EditorState): void { this.states.push(state); }
  pop(): EditorState | undefined { return this.states.pop(); }
}

const editor = new Editor();
const history = new History();

editor.type("Hello");
history.push(editor.save());
editor.type(" World");
console.log(editor.toString()); // "Hello World" (cursor: 11)
history.pop() && editor.restore(history.pop() ?? editor.save());
// Restores previous state
```

---

### 18. Observer

**Intent:** Define a one-to-many dependency between objects so that when one object changes state, all dependents are notified and updated automatically.

**Problem it solves:** Tight coupling between a subject and its dependents makes the system rigid — adding a new dependent requires modifying the subject. Observer inverts this: dependents register themselves with the subject, and the subject broadcasts changes without knowing who's listening.

**TypeScript-specific approach:** TypeScript allows typed observer interfaces: `Observer<T>` with `update(event: T): void`. Generic `EventEmitter<Events>` classes using mapped types provide full type safety for event names and payloads — calling `.emit("nonExistentEvent", ...)` is a compile error. This is far superior to Node.js's `EventEmitter` which uses strings and `any`. The built-in `EventTarget` interface in modern TypeScript also supports typed custom events.

**Key TypeScript features:** Generic observer type `Observer<T>`, mapped type event maps `{ [K in keyof E]: (data: E[K]) => void }`, `Set<Observer>` for deduplication, typed `EventEmitter` class.

**When to use:**
- MVC/MVVM: model notifying views of changes
- Event-driven systems, reactive programming
- When an abstraction has two aspects, one dependent on the other
- Notification systems, real-time data feeds

**When NOT to use:**
- When observers always execute in a predictable, synchronous order — a direct call is simpler
- When the update chain is long and creates performance issues (fan-out explosions)
- When memory leaks from unregistered observers are a risk (always provide `unsubscribe`)

```typescript
type EventMap = {
  priceChange: { symbol: string; price: number };
  volumeChange: { symbol: string; volume: number };
};

class TypedEventEmitter<Events extends Record<string, unknown>> {
  private listeners = new Map<keyof Events, Set<(data: unknown) => void>>();

  on<K extends keyof Events>(event: K, listener: (data: Events[K]) => void): () => void {
    if (!this.listeners.has(event)) this.listeners.set(event, new Set());
    this.listeners.get(event)!.add(listener as (data: unknown) => void);
    return () => this.listeners.get(event)?.delete(listener as (data: unknown) => void);
  }

  emit<K extends keyof Events>(event: K, data: Events[K]): void {
    this.listeners.get(event)?.forEach(fn => fn(data));
  }
}

const market = new TypedEventEmitter<EventMap>();

const unsubscribe = market.on("priceChange", ({ symbol, price }) => {
  console.log(`${symbol}: $${price}`);
});

market.emit("priceChange", { symbol: "AAPL", price: 182.5 });
// AAPL: $182.5
unsubscribe(); // cleanup
```

---

### 19. State

**Intent:** Allow an object to alter its behavior when its internal state changes, making it appear to change its class.

**Problem it solves:** Objects with state-dependent behavior often accumulate large `if/else` or `switch` statements scattered across many methods. Adding a new state means touching all methods. The State pattern encapsulates each state's behavior in its own class, eliminating conditionals and making state transitions explicit.

**TypeScript-specific approach:** Define a `State` interface with all state-dependent methods. The `Context` class holds a current state object and delegates method calls to it. State classes implement the interface and receive the `Context` to trigger state transitions (`context.setState(new NewState())`). TypeScript discriminated unions provide a functional alternative: `type TrafficLight = { state: "red" } | { state: "green" } | { state: "yellow" }` with exhaustive `switch` statements — excellent for simple state machines.

**Key TypeScript features:** Interface for state contract, `Context` delegation pattern, discriminated union state machines, exhaustive `switch` with `never` checks, optional `readonly` on state objects.

**When to use:**
- Objects with state-dependent behavior that changes at runtime (vending machines, traffic lights, order workflows)
- When the state transitions are complex and need to be documented explicitly
- When eliminating large conditional blocks

**When NOT to use:**
- When the number of states is small and transitions are simple — a few conditionals are fine
- When state objects carry significant overhead (instantiation cost) for frequently-changing state
- When the state machine is better expressed as a library (XState) than hand-rolled classes

```typescript
interface VendingMachineState {
  insertCoin(): void;
  selectProduct(): void;
  dispense(): void;
}

class VendingMachine {
  private state: VendingMachineState;
  readonly idle: VendingMachineState;
  readonly hasCoin: VendingMachineState;

  constructor() {
    this.idle = new IdleState(this);
    this.hasCoin = new HasCoinState(this);
    this.state = this.idle;
  }

  setState(state: VendingMachineState): void { this.state = state; }
  insertCoin(): void { this.state.insertCoin(); }
  selectProduct(): void { this.state.selectProduct(); }
  dispense(): void { this.state.dispense(); }
}

class IdleState implements VendingMachineState {
  constructor(private machine: VendingMachine) {}
  insertCoin(): void {
    console.log("Coin inserted");
    this.machine.setState(this.machine.hasCoin);
  }
  selectProduct(): void { console.log("Insert coin first"); }
  dispense(): void { console.log("Insert coin first"); }
}

class HasCoinState implements VendingMachineState {
  constructor(private machine: VendingMachine) {}
  insertCoin(): void { console.log("Coin already inserted"); }
  selectProduct(): void { console.log("Product selected"); }
  dispense(): void {
    console.log("Dispensing product");
    this.machine.setState(this.machine.idle);
  }
}

const vm = new VendingMachine();
vm.selectProduct(); // Insert coin first
vm.insertCoin();    // Coin inserted
vm.selectProduct(); // Product selected
vm.dispense();      // Dispensing product
```

---

### 20. Strategy

**Intent:** Define a family of algorithms, encapsulate each one, and make them interchangeable so that the algorithm can vary independently from clients that use it.

**Problem it solves:** Hardcoding algorithms in client classes makes it impossible to swap them at runtime or add new ones without modifying client code. Open/Closed principle violations abound. Strategy externalizes the algorithm so clients choose and swap strategies without changing their own code.

**TypeScript-specific approach:** Define a `Strategy` interface or function type. For simple strategies, TypeScript function types are elegant: `type SortStrategy<T> = (a: T, b: T) => number`. For complex strategies with multiple methods, interface-based classes are appropriate. TypeScript generics make strategies type-safe over varied data types. Passing strategies via constructor (static) or setter (dynamic) are both idiomatic.

**Key TypeScript features:** Function types as strategies (first-class functions), generic strategy interfaces, union types to constrain strategy options, `readonly` strategy field for immutable strategy assignment.

**When to use:**
- When you need to switch algorithms at runtime (sorting, compression, validation, payment processing)
- When you have multiple variants of an algorithm and want to avoid conditionals
- When you want to isolate algorithm implementation from the code that uses it

**When NOT to use:**
- When there's only one algorithm variant — the abstraction is unnecessary
- When clients never need to switch algorithms — just inline the logic
- When the strategy is a single function — prefer passing functions directly rather than wrapping in objects

```typescript
type ValidationStrategy = (value: string) => { valid: boolean; error?: string };

const emailStrategy: ValidationStrategy = (value) => {
  const valid = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value);
  return { valid, error: valid ? undefined : "Invalid email format" };
};

const minLengthStrategy = (min: number): ValidationStrategy => (value) => {
  const valid = value.length >= min;
  return { valid, error: valid ? undefined : `Must be at least ${min} characters` };
};

class FormField {
  private strategies: ValidationStrategy[] = [];

  addValidator(strategy: ValidationStrategy): this {
    this.strategies.push(strategy);
    return this;
  }

  validate(value: string): string[] {
    return this.strategies
      .map(s => s(value))
      .filter(r => !r.valid)
      .map(r => r.error!);
  }
}

const emailField = new FormField()
  .addValidator(emailStrategy)
  .addValidator(minLengthStrategy(5));

console.log(emailField.validate("bad")); // ["Invalid email format", "Must be at least 5 characters"]
console.log(emailField.validate("user@example.com")); // []
```

---

### 21. Template Method

**Intent:** Define the skeleton of an algorithm in a base class, deferring some steps to subclasses, so subclasses can redefine certain steps without changing the algorithm's structure.

**Problem it solves:** When multiple classes implement the same algorithm with minor variations, code duplication is common. Extracting the common skeleton into a base class and leaving variant steps as abstract methods eliminates duplication while preserving customization. The base class controls the overall structure ("Hollywood principle: don't call us, we'll call you").

**TypeScript-specific approach:** Define a base class with a `final`-like public `templateMethod()` (TypeScript has no `final` keyword, but convention and `protected` limit override). Abstract methods for variant steps are enforced by TypeScript's `abstract` keyword — subclasses that don't implement them produce compile errors. Optional hook methods with default (no-op) implementations let subclasses selectively customize without being forced to implement every step.

**Key TypeScript features:** `abstract` class and methods, `protected` for steps callable by subclasses, convention for "final" template methods, optional hook methods with default implementations.

**When to use:**
- When multiple classes share the same overall algorithm but differ in specific steps
- Framework hooks (`onInit`, `afterRender`, etc.)
- Data processing pipelines where the parse-process-output structure is fixed but each step varies
- Test fixtures with a fixed setUp/run/tearDown structure

**When NOT to use:**
- When the algorithm variations are too numerous — Strategy is more flexible (favors composition over inheritance)
- When subclasses need to override the template method itself (breaks the pattern's guarantee)
- When inheritance hierarchies become deep and hard to follow

```typescript
abstract class ReportGenerator {
  // Template method — defines the invariant structure
  generate(): string {
    const data = this.fetchData();
    const processed = this.processData(data);
    const formatted = this.format(processed);
    this.afterGenerate(); // optional hook
    return formatted;
  }

  protected abstract fetchData(): Record<string, number>[];
  protected abstract format(data: Record<string, number>[]): string;

  protected processData(data: Record<string, number>[]): Record<string, number>[] {
    return data.filter(row => Object.values(row).every(v => v > 0));
  }

  protected afterGenerate(): void {} // hook — override if needed
}

class CSVReport extends ReportGenerator {
  protected fetchData() { return [{ revenue: 100, cost: 50 }, { revenue: -5, cost: 10 }]; }
  protected format(data: Record<string, number>[]): string {
    const headers = Object.keys(data[0]).join(",");
    const rows = data.map(row => Object.values(row).join(","));
    return [headers, ...rows].join("\n");
  }
}

class JSONReport extends ReportGenerator {
  protected fetchData() { return [{ revenue: 200, cost: 80 }]; }
  protected format(data: Record<string, number>[]): string {
    return JSON.stringify(data, null, 2);
  }
}

console.log(new CSVReport().generate());
// revenue,cost
// 100,50
```

---

### 22. Visitor

**Intent:** Represent an operation to be performed on elements of an object structure, letting you define a new operation without changing the element classes.

**Problem it solves:** Adding new operations to a stable class hierarchy forces modifying every class in the hierarchy. With Visitor, operations are externalized into Visitor objects. Adding a new operation means adding a new Visitor class without touching the element hierarchy. The tradeoff: adding new element types requires updating all visitors.

**TypeScript-specific approach:** Define a `Visitor` interface with an `visit` overload for each concrete element type. Elements implement `accept(visitor: Visitor): void`. TypeScript's method overloading and union types enable type-safe dispatch. A cleaner TypeScript approach uses discriminated unions with `switch` statements instead of double-dispatch — for sealed hierarchies (union types), this eliminates the visitor interface entirely while keeping type safety and exhaustiveness checking via `never`.

**Key TypeScript features:** Method overloading for typed `visit` methods, `accept` double-dispatch, discriminated union alternative, exhaustive `switch` with `never` for sealed hierarchies.

**When to use:**
- When you need to perform many distinct and unrelated operations on an object structure without cluttering the element classes
- Compilers/interpreters (AST traversal, code generation, type checking, pretty-printing)
- Document export to multiple formats
- When the element hierarchy is stable but operations are frequently added

**When NOT to use:**
- When the element hierarchy changes frequently (every new element type breaks all visitors)
- When elements have only one or two operations — it's simpler to add methods directly
- When access to private element state is required (visitors may not have access)

```typescript
// Discriminated union approach — idiomatic TypeScript
type Expr =
  | { kind: "number"; value: number }
  | { kind: "add"; left: Expr; right: Expr }
  | { kind: "multiply"; left: Expr; right: Expr };

// Visitor as a function over the discriminated union
function evaluate(expr: Expr): number {
  switch (expr.kind) {
    case "number": return expr.value;
    case "add": return evaluate(expr.left) + evaluate(expr.right);
    case "multiply": return evaluate(expr.left) * evaluate(expr.right);
    // TypeScript exhaustiveness: if a new kind is added and not handled,
    // this switch will produce a type error.
  }
}

function prettyPrint(expr: Expr): string {
  switch (expr.kind) {
    case "number": return `${expr.value}`;
    case "add": return `(${prettyPrint(expr.left)} + ${prettyPrint(expr.right)})`;
    case "multiply": return `(${prettyPrint(expr.left)} * ${prettyPrint(expr.right)})`;
  }
}

const ast: Expr = {
  kind: "add",
  left: { kind: "number", value: 3 },
  right: { kind: "multiply", left: { kind: "number", value: 4 }, right: { kind: "number", value: 5 } }
};

console.log(prettyPrint(ast)); // (3 + (4 * 5))
console.log(evaluate(ast));    // 23
```

---

### 23. Interpreter

**Intent:** Given a language, define a representation for its grammar along with an interpreter that uses the representation to interpret sentences in the language.

**Problem it solves:** When you have a simple language or domain-specific language (DSL) whose sentences need to be interpreted repeatedly, representing each grammar rule as a class makes the grammar easy to extend by adding new rule classes. Suitable for simple grammars; complex grammars are better served by parser generators.

**TypeScript-specific approach:** Each grammar rule becomes a class implementing an `Expression` interface with an `interpret(context: Context): T` method. Terminal expressions (literals) and non-terminal expressions (operators) form a composite-like tree. TypeScript's discriminated unions and recursive types model the grammar tree naturally. For practical DSLs in TypeScript, template literal types (`type Email = `${string}@${string}.${string}`` ) can embed simple grammar validation at the type level — a unique TypeScript-specific capability.

**Key TypeScript features:** Recursive type definitions for expression trees, generic `interpret<T>` method, template literal types for type-level grammar, discriminated unions for rule representation.

**When to use:**
- When the grammar is simple and stable (boolean expression evaluators, simple query languages, configuration DSLs)
- When efficiency is not critical (Interpreter builds many small objects)
- SQL-like query builders, search filter DSLs, rule engines

**When NOT to use:**
- For complex grammars — the class-per-rule approach leads to an unmaintainable class explosion (use ANTLR, PEG.js, or Chevrotain instead)
- When performance is critical — the composite tree is slower than a generated parser
- For one-time use — `eval` (carefully sandboxed) or a simple regex may suffice

```typescript
interface BooleanExpression {
  interpret(context: Record<string, boolean>): boolean;
}

class Variable implements BooleanExpression {
  constructor(private name: string) {}
  interpret(ctx: Record<string, boolean>): boolean { return ctx[this.name] ?? false; }
}

class AndExpression implements BooleanExpression {
  constructor(private left: BooleanExpression, private right: BooleanExpression) {}
  interpret(ctx: Record<string, boolean>): boolean {
    return this.left.interpret(ctx) && this.right.interpret(ctx);
  }
}

class OrExpression implements BooleanExpression {
  constructor(private left: BooleanExpression, private right: BooleanExpression) {}
  interpret(ctx: Record<string, boolean>): boolean {
    return this.left.interpret(ctx) || this.right.interpret(ctx);
  }
}

class NotExpression implements BooleanExpression {
  constructor(private expr: BooleanExpression) {}
  interpret(ctx: Record<string, boolean>): boolean { return !this.expr.interpret(ctx); }
}

// Rule: (isAdmin OR isEditor) AND NOT isBanned
const rule = new AndExpression(
  new OrExpression(new Variable("isAdmin"), new Variable("isEditor")),
  new NotExpression(new Variable("isBanned"))
);

console.log(rule.interpret({ isAdmin: true, isBanned: false }));  // true
console.log(rule.interpret({ isEditor: true, isBanned: true }));  // false
console.log(rule.interpret({ isAdmin: false, isEditor: false })); // false
```

---

## Summary & Comparison Table

| # | Pattern | Category | Intent | Key TS Feature | Primary Use Case |
|---|---------|----------|--------|----------------|-----------------|
| 1 | **Singleton** | Creational | One instance, global access | `private` constructor, `static` | Config, logging, connection pool |
| 2 | **Factory Method** | Creational | Subclass decides which class to instantiate | `abstract` class/method | Plugin systems, transport layers |
| 3 | **Abstract Factory** | Creational | Create families of related objects | Multiple interfaces, structural typing | Theme systems, cross-platform UI |
| 4 | **Builder** | Creational | Step-by-step complex object construction | Polymorphic `this`, method chaining | Query builders, HTTP requests |
| 5 | **Prototype** | Creational | Clone existing instances | `Cloneable<T>` interface, `structuredClone` | Game objects, document templates |
| 6 | **Adapter** | Structural | Convert incompatible interfaces | Structural typing, composition | Third-party integration, legacy systems |
| 7 | **Bridge** | Structural | Decouple abstraction from implementation | Interface + constructor injection | Platform rendering, DB drivers |
| 8 | **Composite** | Structural | Treat tree nodes uniformly | Shared interface, recursive types | File systems, UI trees, org charts |
| 9 | **Decorator** | Structural | Add responsibilities dynamically | Wrapping interface, language decorators | Middleware, caching, logging |
| 10 | **Facade** | Structural | Simplified interface to subsystem | Composition, `private` encapsulation | Libraries, layered architectures |
| 11 | **Flyweight** | Structural | Share fine-grained objects efficiently | `Map<K,V>` cache, `readonly` intrinsic state | Text renderers, particle systems |
| 12 | **Proxy** | Structural | Surrogate with controlled access | Interface + ES6 `Proxy`, `ProxyHandler<T>` | Caching, auth, lazy loading |
| 13 | **Chain of Responsibility** | Behavioral | Pass request through handler chain | Generic handler interface, optional chaining | Middleware, approval workflows |
| 14 | **Command** | Behavioral | Encapsulate request as object | Interface with `execute`/`undo`, closure | Undo/redo, task queues, macros |
| 15 | **Iterator** | Behavioral | Sequential access without exposing structure | `Iterable<T>`, `Symbol.iterator`, generators | Collections, lazy sequences |
| 16 | **Mediator** | Behavioral | Centralize object communication | Typed event maps, mapped types | Chat rooms, UI form dependencies |
| 17 | **Memento** | Behavioral | Capture and restore state | `readonly` state objects, closures, stacks | Undo/redo, snapshots, checkpoints |
| 18 | **Observer** | Behavioral | Notify dependents of state changes | Generic `Observer<T>`, typed `EventEmitter` | MVC, event systems, reactive UI |
| 19 | **State** | Behavioral | Behavior changes with state | Discriminated unions, delegation pattern | Workflows, UI states, FSMs |
| 20 | **Strategy** | Behavioral | Interchangeable algorithm family | Function types, generics | Sorting, validation, payment |
| 21 | **Template Method** | Behavioral | Fixed algorithm skeleton, variant steps | `abstract` methods, `protected` hooks | Frameworks, data pipelines, reports |
| 22 | **Visitor** | Behavioral | Operations on stable hierarchies | Discriminated unions, exhaustive `switch` | AST traversal, export formats |
| 23 | **Interpreter** | Behavioral | Interpret sentences of a grammar | Recursive types, template literal types | DSLs, rule engines, query parsers |

---

## Pattern Selection Guide

**Choosing between patterns with similar intent:**

- **Factory Method vs Abstract Factory**: Factory Method uses inheritance (one product); Abstract Factory uses composition (product families).
- **Strategy vs State**: Strategy changes algorithms deliberately from outside; State changes behavior automatically as internal state transitions.
- **Decorator vs Proxy**: Decorator adds behavior; Proxy controls access. Both wrap an object but differ in intent.
- **Facade vs Adapter**: Facade simplifies a subsystem; Adapter makes incompatible interfaces compatible.
- **Composite vs Decorator**: Both involve trees, but Composite is about part-whole hierarchies; Decorator is about adding responsibilities.
- **Command vs Strategy**: Both encapsulate behavior, but Command focuses on request history and undo; Strategy focuses on algorithm interchangeability.
- **Observer vs Mediator**: Observer is one-to-many, direct; Mediator is many-to-many through a hub.
- **Template Method vs Strategy**: Template Method uses inheritance; Strategy uses composition. Prefer Strategy for more flexibility.

**TypeScript-specific pattern considerations:**

- Use **discriminated unions + exhaustive switch** as a functional alternative to State, Visitor, and Interpreter when the type hierarchy is sealed.
- Use **function types** as a lightweight alternative to single-method Strategy and Command interfaces.
- Use **generator functions** to implement Iterator without boilerplate.
- Use **TypeScript decorators** for cross-cutting concerns instead of the GoF Decorator class pattern when working with classes.
- Use **module-level exports** as the simplest Singleton implementation — one module, one instance.
- Use **template literal types** and **conditional types** to enforce grammar and protocol rules at the type level, extending the Interpreter pattern into the type system itself.
