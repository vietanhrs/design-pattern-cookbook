# 🐹 Design Patterns in Go

A comprehensive guide to all 23 Gang of Four (GoF) design patterns, explained and implemented idiomatically in Go.

## Why Design Patterns in Go Are Different

Go is not a traditional OOP language. There are no classes, no inheritance, no method overloading, and no generics (until Go 1.18). This fundamentally changes how design patterns are expressed:

- **Interfaces are implicit** — any type that implements an interface's methods satisfies it, without `implements` keyword
- **Composition over inheritance** — embedding replaces class hierarchies
- **First-class functions** — many patterns that require classes in Java are just functions in Go
- **Concurrency primitives** — goroutines and channels provide alternatives to some behavioral patterns
- **Package-level encapsulation** — unexported types replace access modifiers

Some patterns become simpler. Others become unnecessary. A few require creative adaptations. This guide shows you how each pattern maps to idiomatic Go.

---

## Creational Patterns

Creational patterns deal with object creation mechanisms, trying to create objects in a manner suitable to the situation.

### 1. Abstract Factory

**Intent:** Provide an interface for creating families of related objects without specifying their concrete types.

**Go Approach:** Use an interface whose methods return other interfaces. Factory implementations are struct types that satisfy the factory interface.

```go
// Abstract factory interface
type UIFactory interface {
    CreateButton() Button
    CreateCheckbox() Checkbox
}

// Concrete factory
type MaterialFactory struct{}

func (m *MaterialFactory) CreateButton() Button {
    return &MaterialButton{}
}
```

**Key Go Features:**
- Implicit interface satisfaction — factories don't declare they implement the interface
- Return interface types from factory methods
- Package-level factory functions (`NewMaterialFactory()`) are idiomatic

**When to Use:**
- When your system needs to work with multiple families of related products
- When you want to enforce that products from the same family are used together

**Go Alternative:** For simple cases, a factory function with a config parameter is more idiomatic than a full abstract factory hierarchy.

---

### 2. Builder

**Intent:** Construct complex objects step by step, allowing different representations from the same construction process.

**Go Approach:** The **Functional Options** pattern is Go's idiomatic replacement for Builder in many cases. For complex multi-step construction, a traditional builder with method chaining works well.

```go
// Functional Options (idiomatic Go)
type ServerOption func(*Server)

func WithPort(port int) ServerOption {
    return func(s *Server) { s.port = port }
}

func NewServer(opts ...ServerOption) *Server {
    s := &Server{port: 8080} // defaults
    for _, opt := range opts {
        opt(s)
    }
    return s
}

// Usage
server := NewServer(WithPort(9090), WithTimeout(30*time.Second))
```

```go
// Traditional Builder (for complex multi-step)
type QueryBuilder struct {
    table   string
    wheres  []string
    orderBy string
}

func (b *QueryBuilder) From(table string) *QueryBuilder {
    b.table = table
    return b
}

func (b *QueryBuilder) Where(cond string) *QueryBuilder {
    b.wheres = append(b.wheres, cond)
    return b
}

func (b *QueryBuilder) Build() string { /* ... */ }
```

**When to Use:**
- Functional Options: configuring structs with many optional parameters
- Builder: multi-step construction where order matters or intermediate validation is needed

**When NOT to Use:** If the struct has < 5 fields and all are required, just use a constructor function.

---

### 3. Factory Method

**Intent:** Define an interface for creating an object, but let implementers decide which type to instantiate.

**Go Approach:** Factory functions are the most common pattern in Go's standard library. `New` prefix is conventional.

```go
// Factory function (most common in Go)
func NewLogger(logType string) Logger {
    switch logType {
    case "file":
        return &FileLogger{}
    case "console":
        return &ConsoleLogger{}
    default:
        return &ConsoleLogger{}
    }
}

// Interface-based factory method
type NotificationFactory interface {
    CreateNotification(message string) Notification
}
```

**Key Go Features:**
- `New*()` functions are the standard factory pattern
- Return interface types for polymorphism
- `switch` statements for type selection

**Real-World Go Examples:** `errors.New()`, `bufio.NewReader()`, `http.NewRequest()`

---

### 4. Prototype

**Intent:** Create new objects by cloning existing ones.

**Go Approach:** Define a `Clone()` method on the interface. Be careful with deep vs shallow copies — Go's value semantics for structs help, but slices and maps need manual deep copy.

```go
type Cloneable interface {
    Clone() Cloneable
}

type Document struct {
    Title    string
    Content  string
    Metadata map[string]string
}

func (d *Document) Clone() Cloneable {
    // Deep copy the map
    meta := make(map[string]string)
    for k, v := range d.Metadata {
        meta[k] = v
    }
    return &Document{
        Title:    d.Title,
        Content:  d.Content,
        Metadata: meta,
    }
}
```

**When to Use:**
- When object creation is expensive (DB queries, network calls)
- When you need many variations of a complex object
- Configuration templates

**Gotcha:** Always deep-copy reference types (slices, maps, pointers) to avoid shared state bugs.

---

### 5. Singleton

**Intent:** Ensure a class has only one instance and provide a global point of access to it.

**Go Approach:** `sync.Once` is the idiomatic, thread-safe way to implement Singleton in Go.

```go
var (
    instance *Database
    once     sync.Once
)

func GetDatabase() *Database {
    once.Do(func() {
        instance = &Database{
            connections: make(map[string]*Connection),
        }
    })
    return instance
}
```

**Key Go Features:**
- `sync.Once` guarantees exactly one execution, even with concurrent goroutines
- Package-level variables with unexported types prevent external instantiation
- `init()` functions are another option but less flexible

**When NOT to Use:** Singleton makes testing harder. Consider dependency injection instead — pass the instance explicitly rather than using a global.

---

## Structural Patterns

Structural patterns deal with object composition, creating relationships between objects to form larger structures.

### 6. Adapter

**Intent:** Convert the interface of a type into another interface clients expect.

**Go Approach:** Create a wrapper struct that embeds or references the adaptee and implements the target interface.

```go
// Target interface
type PaymentProcessor interface {
    ProcessPayment(amount float64, currency string) error
}

// Adaptee (third-party SDK with different interface)
type StripeClient struct{}
func (s *StripeClient) Charge(cents int64, cur string) (*StripeResult, error) { /* ... */ }

// Adapter
type StripeAdapter struct {
    client *StripeClient
}

func (a *StripeAdapter) ProcessPayment(amount float64, currency string) error {
    cents := int64(amount * 100)
    _, err := a.client.Charge(cents, currency)
    return err
}
```

**Go-Specific Note:** Go's implicit interfaces make adapters particularly clean — the adapter just needs to implement the right methods, no explicit declaration needed.

**When to Use:** Integrating third-party libraries, legacy code, or external APIs with different interfaces.

---

### 7. Bridge

**Intent:** Separate an abstraction from its implementation so that the two can vary independently.

**Go Approach:** Store an interface as a field in the abstraction struct. This is natural in Go since there's no inheritance to create tight coupling.

```go
// Implementation interface
type Renderer interface {
    RenderCircle(x, y, radius float64)
    RenderRect(x, y, w, h float64)
}

// Abstraction
type Shape struct {
    renderer Renderer
}

type Circle struct {
    Shape
    x, y, radius float64
}

func (c *Circle) Draw() {
    c.renderer.RenderCircle(c.x, c.y, c.radius)
}
```

**When to Use:**
- When you want to switch implementations at runtime
- When both abstraction and implementation need to be extended independently
- Cross-platform rendering, multiple database drivers

---

### 8. Composite

**Intent:** Compose objects into tree structures to represent part-whole hierarchies. Clients treat individual objects and compositions uniformly.

**Go Approach:** Define a component interface, then implement it for both leaf and composite nodes. Composites hold a slice of the component interface.

```go
type FileSystem interface {
    Name() string
    Size() int64
    Display(indent string)
}

type File struct {
    name string
    size int64
}

type Directory struct {
    name     string
    children []FileSystem
}

func (d *Directory) Size() int64 {
    var total int64
    for _, child := range d.children {
        total += child.Size()
    }
    return total
}
```

**When to Use:** File systems, UI widget trees, organizational hierarchies, menu structures.

---

### 9. Decorator

**Intent:** Attach additional responsibilities to an object dynamically.

**Go Approach:** This is extremely natural in Go, especially for `http.Handler`. Decorators are functions that take an interface and return the same interface with added behavior.

```go
// Middleware pattern (Go's most common Decorator)
type Middleware func(http.Handler) http.Handler

func Logging(next http.Handler) http.Handler {
    return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
        log.Printf("%s %s", r.Method, r.URL.Path)
        next.ServeHTTP(w, r)
    })
}

func Auth(next http.Handler) http.Handler {
    return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
        if !isAuthenticated(r) {
            http.Error(w, "Unauthorized", 401)
            return
        }
        next.ServeHTTP(w, r)
    })
}

// Stack decorators
handler := Auth(Logging(myHandler))
```

**Real-World Go Examples:**
- `net/http` middleware chain
- `io.Reader` wrappers: `bufio.NewReader(gzip.NewReader(file))`

**This is THE most Go-idiomatic pattern.** If you learn one pattern well in Go, make it this one.

---

### 10. Facade

**Intent:** Provide a simplified interface to a complex subsystem.

**Go Approach:** A struct that composes multiple subsystems and exposes simple methods.

```go
type OrderFacade struct {
    inventory *InventoryService
    payment   *PaymentService
    shipping  *ShippingService
    notifier  *NotificationService
}

func (f *OrderFacade) PlaceOrder(item string, qty int, card string) error {
    if err := f.inventory.Reserve(item, qty); err != nil {
        return err
    }
    if err := f.payment.Charge(card, calculateTotal(item, qty)); err != nil {
        f.inventory.Release(item, qty)
        return err
    }
    trackingID := f.shipping.Ship(item, qty)
    f.notifier.Send(fmt.Sprintf("Order shipped: %s", trackingID))
    return nil
}
```

**When to Use:** Simplifying complex library interactions, creating clean API boundaries between packages.

---

### 11. Flyweight

**Intent:** Use sharing to support large numbers of fine-grained objects efficiently.

**Go Approach:** Use a map as a cache/pool. The flyweight stores shared (intrinsic) state; callers pass unique (extrinsic) state.

```go
type TreeType struct {
    Name    string
    Color   string
    Texture string // shared, expensive data
}

type TreeFactory struct {
    cache map[string]*TreeType
}

func (f *TreeFactory) GetTreeType(name, color, texture string) *TreeType {
    key := name + "_" + color
    if tt, ok := f.cache[key]; ok {
        return tt
    }
    tt := &TreeType{Name: name, Color: color, Texture: texture}
    f.cache[key] = tt
    return tt
}
```

**When to Use:** Games (particles, tiles), text editors (character formatting), caching expensive objects.

**Go-Specific:** `sync.Pool` is Go's built-in flyweight-like mechanism for temporary object reuse.

---

### 12. Proxy

**Intent:** Provide a surrogate or placeholder for another object to control access to it.

**Go Approach:** Implement the same interface as the real subject, adding control logic.

```go
type Database interface {
    Query(sql string) ([]Row, error)
    Execute(sql string) error
}

// Caching proxy
type CachingProxy struct {
    db    Database
    cache map[string][]Row
    mu    sync.RWMutex
}

func (p *CachingProxy) Query(sql string) ([]Row, error) {
    p.mu.RLock()
    if cached, ok := p.cache[sql]; ok {
        p.mu.RUnlock()
        return cached, nil
    }
    p.mu.RUnlock()

    rows, err := p.db.Query(sql)
    if err == nil {
        p.mu.Lock()
        p.cache[sql] = rows
        p.mu.Unlock()
    }
    return rows, err
}
```

**Types of Proxy in Go:**
- **Caching proxy** — cache expensive operations
- **Logging proxy** — log all method calls
- **Access control proxy** — check permissions
- **Rate limiting proxy** — `golang.org/x/time/rate`

---

## Behavioral Patterns

Behavioral patterns deal with algorithms and the assignment of responsibilities between objects.

### 13. Chain of Responsibility

**Intent:** Pass requests along a chain of handlers. Each handler decides to process the request or pass it to the next handler.

**Go Approach:** Each handler holds a reference to the next handler. HTTP middleware is the quintessential Go example.

```go
type Handler interface {
    Handle(request *Request)
    SetNext(handler Handler)
}

type BaseHandler struct {
    next Handler
}

func (b *BaseHandler) SetNext(h Handler) {
    b.next = h
}

func (b *BaseHandler) HandleNext(r *Request) {
    if b.next != nil {
        b.next.Handle(r)
    }
}
```

**Real-World Go:** `net/http` middleware, logging pipelines, validation chains.

**Go Alternative:** Functional chains using `func(next Handler) Handler` are often cleaner.

---

### 14. Command

**Intent:** Encapsulate a request as an object, allowing parameterization, queuing, and undo operations.

**Go Approach:** Commands are interfaces with an `Execute()` method. For simple cases, `func()` closures work perfectly.

```go
// Interface-based
type Command interface {
    Execute()
    Undo()
}

type InsertTextCommand struct {
    editor   *Editor
    text     string
    position int
}

func (c *InsertTextCommand) Execute() {
    c.editor.Insert(c.text, c.position)
}

func (c *InsertTextCommand) Undo() {
    c.editor.Delete(c.position, len(c.text))
}

// Closure-based (simpler, no undo)
type SimpleCommand func()

func NewPrintCommand(msg string) SimpleCommand {
    return func() { fmt.Println(msg) }
}
```

**When to Use:** Undo/redo systems, task queues, macro recording, transaction logging.

---

### 15. Interpreter

**Intent:** Define a grammar and an interpreter for a language.

**Go Approach:** Build an AST with expression interfaces and evaluate recursively.

```go
type Expression interface {
    Interpret(context map[string]int) int
}

type NumberExpr struct {
    value int
}

func (n *NumberExpr) Interpret(_ map[string]int) int {
    return n.value
}

type AddExpr struct {
    left, right Expression
}

func (a *AddExpr) Interpret(ctx map[string]int) int {
    return a.left.Interpret(ctx) + a.right.Interpret(ctx)
}
```

**When to Use:** DSLs, rule engines, query parsers, mathematical expression evaluators.

**When NOT to Use:** For complex grammars, use a proper parser generator (`goyacc`, ANTLR).

---

### 16. Iterator

**Intent:** Provide a way to access elements of a collection sequentially without exposing its underlying representation.

**Go Approach:** Go's `range` keyword handles most iteration. For custom iterators, use channels or the callback pattern.

```go
// Channel-based iterator (concurrent, lazy)
func (t *Tree) InOrder() <-chan int {
    ch := make(chan int)
    go func() {
        defer close(ch)
        t.inorder(t.root, ch)
    }()
    return ch
}

for val := range tree.InOrder() {
    fmt.Println(val)
}

// Callback-based (no goroutine overhead)
func (t *Tree) ForEach(fn func(int) bool) {
    t.forEach(t.root, fn)
}

// Go 1.23+ range-over-func iterators
func (t *Tree) All() iter.Seq[int] {
    return func(yield func(int) bool) {
        t.all(t.root, yield)
    }
}
```

**Go-Specific:**
- `range` is built-in for slices, maps, channels, strings
- Go 1.23 introduced `iter.Seq` for custom range-compatible iterators
- Channel iterators are elegant but have goroutine overhead

---

### 17. Mediator

**Intent:** Define an object that encapsulates how a set of objects interact, promoting loose coupling.

**Go Approach:** The mediator holds references to all colleagues. Colleagues communicate through the mediator instead of directly.

```go
type ChatRoom interface {
    SendMessage(message string, sender *User)
    AddUser(user *User)
}

type ConcreteChatRoom struct {
    users []*User
}

func (c *ConcreteChatRoom) SendMessage(msg string, sender *User) {
    for _, user := range c.users {
        if user != sender {
            user.Receive(msg, sender.name)
        }
    }
}
```

**Go Alternative:** Channels can serve as mediators in concurrent systems — goroutines communicate through channels rather than directly referencing each other.

---

### 18. Memento

**Intent:** Capture and restore an object's internal state without violating encapsulation.

**Go Approach:** Use unexported fields to maintain encapsulation. The memento stores a snapshot of the originator's state.

```go
// Memento (snapshot)
type EditorMemento struct {
    content  string
    cursorX  int
    cursorY  int
}

// Originator
type Editor struct {
    content string
    cursorX int
    cursorY int
}

func (e *Editor) Save() *EditorMemento {
    return &EditorMemento{
        content: e.content,
        cursorX: e.cursorX,
        cursorY: e.cursorY,
    }
}

func (e *Editor) Restore(m *EditorMemento) {
    e.content = m.content
    e.cursorX = m.cursorX
    e.cursorY = m.cursorY
}

// Caretaker
type History struct {
    mementos []*EditorMemento
}
```

**When to Use:** Undo/redo, game save states, transaction rollback, form drafts.

---

### 19. Observer

**Intent:** Define a one-to-many dependency so that when one object changes state, all dependents are notified.

**Go Approach:** Interface-based observers, or channel-based for concurrent notifications.

```go
// Classic interface approach
type EventListener interface {
    OnEvent(event string, data interface{})
}

type EventEmitter struct {
    listeners map[string][]EventListener
}

func (e *EventEmitter) Subscribe(event string, l EventListener) {
    e.listeners[event] = append(e.listeners[event], l)
}

func (e *EventEmitter) Emit(event string, data interface{}) {
    for _, l := range e.listeners[event] {
        l.OnEvent(event, data)
    }
}

// Channel-based (idiomatic Go for concurrent systems)
type Broker struct {
    subscribers map[string][]chan string
}

func (b *Broker) Subscribe(topic string) <-chan string {
    ch := make(chan string, 10)
    b.subscribers[topic] = append(b.subscribers[topic], ch)
    return ch
}
```

**Go-Specific:** Channel-based pub/sub is often preferred over callback-based Observer in concurrent Go programs because it decouples sender and receiver goroutines naturally.

---

### 20. State

**Intent:** Allow an object to alter its behavior when its internal state changes.

**Go Approach:** States are interfaces. The context holds a current state and delegates behavior to it.

```go
type State interface {
    Handle(ctx *Context)
    String() string
}

type Context struct {
    state State
}

func (c *Context) SetState(s State) {
    fmt.Printf("Transitioning to: %s\n", s)
    c.state = s
}

func (c *Context) Request() {
    c.state.Handle(c)
}
```

**When to Use:** Order processing workflows, game character states, connection state machines, UI navigation.

**Go Alternative:** For simple state machines, a `switch` on an enum-like `int` or `string` constant is often more readable than the full pattern.

---

### 21. Strategy

**Intent:** Define a family of algorithms, encapsulate each one, and make them interchangeable.

**Go Approach:** First-class functions make this pattern trivially easy. For complex strategies with state, use interfaces.

```go
// Function-based (most idiomatic for Go)
type SortStrategy func([]int) []int

func WithBubbleSort(data []int) []int { /* ... */ }
func WithQuickSort(data []int) []int  { /* ... */ }

func Process(data []int, strategy SortStrategy) []int {
    return strategy(data)
}

// Interface-based (when strategy has state/config)
type Compressor interface {
    Compress(data []byte) []byte
    Name() string
}
```

**Go-Specific:** Since Go has first-class functions, the Strategy pattern is often just passing a function. The `sort.Slice()` function is a perfect example:

```go
sort.Slice(people, func(i, j int) bool {
    return people[i].Age < people[j].Age
})
```

**Real-World Go:** `http.HandlerFunc`, `sort.Slice`, template `FuncMap`.

---

### 22. Template Method

**Intent:** Define the skeleton of an algorithm in a base, deferring some steps to implementors.

**Go Approach:** Since Go lacks abstract classes, use an interface for the variable steps and a function for the template.

```go
// Variable steps interface
type DataProcessor interface {
    Extract() []string
    Transform(raw string) Record
    Validate(r Record) bool
}

// Template function (the skeleton)
func ProcessData(p DataProcessor) []Record {
    var results []Record
    for _, raw := range p.Extract() {
        record := p.Transform(raw)
        if p.Validate(record) {
            results = append(results, record)
        }
    }
    return results
}
```

**Go-Specific:** Without abstract base classes, Go uses either:
1. **Top-level function + interface** (shown above) — cleanest
2. **Struct embedding with method override** — possible but less idiomatic
3. **Function fields** — inject step implementations as function values

---

### 23. Visitor

**Intent:** Define a new operation without changing the types of the elements on which it operates.

**Go Approach:** Elements accept a visitor interface. Adding new operations = new visitor implementation.

```go
type Visitor interface {
    VisitFile(f *File)
    VisitDirectory(d *Directory)
    VisitSymlink(s *Symlink)
}

type Node interface {
    Accept(v Visitor)
}

type File struct {
    Name string
    Size int64
}

func (f *File) Accept(v Visitor) {
    v.VisitFile(f)
}

// New operation without changing File/Directory
type SizeCalculator struct {
    TotalSize int64
}

func (s *SizeCalculator) VisitFile(f *File) {
    s.TotalSize += f.Size
}
```

**Go Alternative:** For closed type sets, a `switch` on type assertion is often simpler:

```go
func process(node Node) {
    switch n := node.(type) {
    case *File:
        // handle file
    case *Directory:
        // handle directory
    }
}
```

**When to Use Visitor over type switch:**
- When new operations are added frequently
- When you want to enforce handling of all node types at compile time
- When operations are complex enough to warrant their own types

---

## Pattern Comparison Table

| Pattern | Category | Go Idiom | Complexity | Frequency in Go |
|---------|----------|----------|------------|-----------------|
| Abstract Factory | Creational | Interface returning interfaces | Medium | Low |
| Builder | Creational | Functional Options | Low | **Very High** |
| Factory Method | Creational | `New*()` functions | Low | **Very High** |
| Prototype | Creational | `Clone()` method | Low | Medium |
| Singleton | Creational | `sync.Once` | Low | Medium |
| Adapter | Structural | Wrapper struct | Low | High |
| Bridge | Structural | Interface field | Medium | Medium |
| Composite | Structural | Interface + slice | Medium | High |
| Decorator | Structural | Middleware / wrapping | Low | **Very High** |
| Facade | Structural | Composition struct | Low | High |
| Flyweight | Structural | Map cache | Medium | Low |
| Proxy | Structural | Same interface wrapper | Medium | High |
| Chain of Responsibility | Behavioral | Middleware chain | Medium | **Very High** |
| Command | Behavioral | `func()` closures | Low | Medium |
| Interpreter | Behavioral | AST + interface | High | Low |
| Iterator | Behavioral | `range` / channels / `iter.Seq` | Low | **Very High** |
| Mediator | Behavioral | Central coordinator / channels | Medium | Medium |
| Memento | Behavioral | Snapshot struct | Low | Low |
| Observer | Behavioral | Callbacks / channels | Medium | High |
| State | Behavioral | Interface + context | Medium | Medium |
| Strategy | Behavioral | First-class functions | Low | **Very High** |
| Template Method | Behavioral | Function + interface | Medium | Medium |
| Visitor | Behavioral | Double dispatch / type switch | High | Low |

## Go-Specific Insights

### Patterns That Shine in Go
1. **Decorator/Middleware** — `io.Reader` wrapping and HTTP middleware are quintessential Go
2. **Strategy** — first-class functions eliminate ceremony
3. **Factory Method** — `New*()` is universal convention
4. **Builder** — Functional Options pattern is uniquely Go
5. **Iterator** — built-in `range`, channels, and Go 1.23 `iter.Seq`

### Patterns That Feel Awkward in Go
1. **Abstract Factory** — Go prefers simpler factory functions
2. **Template Method** — no abstract base classes; use functions + interfaces
3. **Visitor** — type switches are usually simpler in Go
4. **Interpreter** — rarely needed; use `text/template` or parser libraries

### Go's Built-in Pattern Support
- `sync.Once` → Singleton
- `range` → Iterator
- `io.Reader/Writer` → Decorator chain
- `http.Handler` → Chain of Responsibility + Decorator
- `sort.Interface` → Strategy (sort.Slice even simpler)
- `context.Context` → implicit parameter passing (replaces some Mediator uses)
- `chan` → Observer / Mediator for concurrent systems

## Further Reading

- [Go Proverbs](https://go-proverbs.github.io/) — Rob Pike's design principles
- [Effective Go](https://go.dev/doc/effective_go) — official style guide
- [Go Code Review Comments](https://github.com/golang/go/wiki/CodeReviewComments) — common idioms
- [Go Patterns](https://github.com/tmrts/go-patterns) — community pattern collection

---

*Each pattern implementation can be found in its respective directory and run with `go run main.go`.*
