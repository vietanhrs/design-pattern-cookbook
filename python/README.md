# 🐍 Design Patterns in Python

A comprehensive guide to all 23 Gang of Four (GoF) design patterns, explained and implemented idiomatically in Python 3.10+.

## Why Python Changes Everything

Python's dynamic nature makes many classical design patterns either simpler, different, or outright unnecessary:

- **Duck typing** — no interfaces needed; if it quacks, it's a duck
- **First-class functions & closures** — Strategy, Command, and Template Method often reduce to functions
- **Decorators** — the `@decorator` syntax is a built-in language feature
- **Metaclasses** — Python's type system is itself programmable
- **ABC & Protocol** — two ways to define contracts: nominal (ABC) and structural (Protocol)
- **`__dunder__` methods** — many patterns integrate with Python's data model

Peter Norvig famously noted that 16 of 23 GoF patterns are "invisible or simpler" in dynamic languages. This guide shows you which ones, and how.

---

## Creational Patterns

### 1. Abstract Factory

**Intent:** Create families of related objects without specifying their concrete classes.

**Pythonic Approach:** Use ABCs to define the factory interface, or simply rely on duck typing.

```python
from abc import ABC, abstractmethod

class UIFactory(ABC):
    @abstractmethod
    def create_button(self) -> "Button": ...
    
    @abstractmethod
    def create_input(self) -> "Input": ...

class MaterialFactory(UIFactory):
    def create_button(self) -> "Button":
        return MaterialButton()
    
    def create_input(self) -> "Input":
        return MaterialInput()
```

**Python-Specific:**
- Type hints + ABC provide documentation and IDE support
- Alternatively, pass factory classes directly as arguments (classes are first-class objects)
- `typing.Protocol` for structural subtyping (no inheritance required)

**When to Use:** Cross-platform UI kits, database abstraction layers, theming systems.

**Simpler Alternative:** In Python, you can often just pass the class itself as a factory:
```python
def create_ui(button_cls, input_cls):
    return button_cls(), input_cls()
```

---

### 2. Builder

**Intent:** Construct complex objects step by step.

**Pythonic Approach:** Use `dataclasses` with `field(default=...)` for simple cases. Method chaining for complex builders.

```python
from dataclasses import dataclass, field

# Dataclass approach (replaces simple builders)
@dataclass
class ServerConfig:
    host: str = "localhost"
    port: int = 8080
    workers: int = 4
    debug: bool = False
    ssl: bool = False

config = ServerConfig(port=9090, debug=True)

# Traditional builder for complex multi-step construction
class QueryBuilder:
    def __init__(self):
        self._table = ""
        self._conditions = []
        self._order = []
    
    def from_table(self, table: str) -> "QueryBuilder":
        self._table = table
        return self
    
    def where(self, condition: str) -> "QueryBuilder":
        self._conditions.append(condition)
        return self
    
    def build(self) -> str:
        query = f"SELECT * FROM {self._table}"
        if self._conditions:
            query += " WHERE " + " AND ".join(self._conditions)
        return query
```

**Built-in Alternatives:**
- `dataclasses` with defaults — covers 80% of Builder use cases
- `**kwargs` — flexible parameter passing
- `attrs` library — even more powerful

**When to Use:** Complex object construction with validation, SQL builders, document generators.

---

### 3. Factory Method

**Intent:** Define an interface for creating objects, letting subclasses decide which class to instantiate.

**Pythonic Approach:** Class methods, module-level functions, or dictionary dispatch.

```python
class Serializer:
    """Factory using dictionary dispatch — Pythonic and extensible."""
    
    _registry: dict[str, type] = {}
    
    @classmethod
    def register(cls, format_name: str, serializer_cls: type):
        cls._registry[format_name] = serializer_cls
    
    @classmethod
    def create(cls, format_name: str) -> "Serializer":
        if format_name not in cls._registry:
            raise ValueError(f"Unknown format: {format_name}")
        return cls._registry[format_name]()

# Registration
Serializer.register("json", JsonSerializer)
Serializer.register("xml", XmlSerializer)

# Usage
s = Serializer.create("json")
```

**Python-Specific:**
- Classes are first-class objects — you can store them in dicts and call them
- `@classmethod` serves as a factory method convention
- Dictionary dispatch replaces `switch/case` from other languages
- Decorators can auto-register classes

---

### 4. Prototype

**Intent:** Create new objects by cloning existing ones.

**Pythonic Approach:** Use `copy.deepcopy()` — Python's standard library already handles this.

```python
import copy

class Document:
    def __init__(self, title: str, content: str, metadata: dict):
        self.title = title
        self.content = content
        self.metadata = metadata
    
    def clone(self) -> "Document":
        return copy.deepcopy(self)

# Even simpler — just use deepcopy directly
template = Document("Template", "...", {"author": "system"})
doc1 = copy.deepcopy(template)
doc1.title = "My Document"
```

**Python-Specific:**
- `copy.copy()` for shallow clone, `copy.deepcopy()` for deep clone
- `__copy__()` and `__deepcopy__()` dunder methods for custom clone behavior
- `dataclasses.replace()` for dataclass instances (shallow)

**When to Use:** Template objects, configuration presets, game entity spawning.

---

### 5. Singleton

**Intent:** Ensure a class has only one instance.

**Pythonic Approaches (multiple):**

```python
# 1. Module-level instance (simplest, most Pythonic)
# config.py
class _Config:
    def __init__(self):
        self.debug = False
        self.db_url = "sqlite:///app.db"

config = _Config()  # The module IS the singleton

# 2. __new__ override
class Database:
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

# 3. Metaclass approach (most robust)
class SingletonMeta(type):
    _instances: dict[type, object] = {}
    
    def __call__(cls, *args, **kwargs):
        if cls not in cls._instances:
            cls._instances[cls] = super().__call__(*args, **kwargs)
        return cls._instances[cls]

class Logger(metaclass=SingletonMeta):
    pass
```

**The Python Way:** Module-level instance is preferred. Python modules are singletons by default — `import config` always returns the same module object.

**When NOT to Use:** Almost always. Use dependency injection instead. Singletons make testing painful.

---

## Structural Patterns

### 6. Adapter

**Intent:** Convert one interface into another that clients expect.

**Pythonic Approach:** Thanks to duck typing, adapters just need to implement the right methods — no interface declaration needed.

```python
# Target protocol (structural typing)
from typing import Protocol

class PaymentGateway(Protocol):
    def charge(self, amount: float, currency: str) -> bool: ...

# Adaptee (third-party library)
class StripeSDK:
    def create_charge(self, amount_cents: int, cur: str) -> dict:
        return {"status": "succeeded"}

# Adapter
class StripeAdapter:
    def __init__(self, sdk: StripeSDK):
        self._sdk = sdk
    
    def charge(self, amount: float, currency: str) -> bool:
        result = self._sdk.create_charge(int(amount * 100), currency)
        return result["status"] == "succeeded"

# Works with any function expecting PaymentGateway (duck typing!)
```

**Python-Specific:** `typing.Protocol` enables structural subtyping — the adapter doesn't need to explicitly inherit from anything.

---

### 7. Bridge

**Intent:** Separate abstraction from implementation so both can vary independently.

**Pythonic Approach:** Composition — store the implementation as an attribute.

```python
class Renderer(Protocol):
    def render_text(self, text: str) -> str: ...
    def render_image(self, url: str) -> str: ...

class HtmlRenderer:
    def render_text(self, text: str) -> str:
        return f"<p>{text}</p>"
    
    def render_image(self, url: str) -> str:
        return f'<img src="{url}" />'

class Page:
    def __init__(self, renderer: Renderer):
        self.renderer = renderer
    
    def render(self, content: list) -> str:
        return "\n".join(
            self.renderer.render_text(c) if isinstance(c, str)
            else self.renderer.render_image(c.url)
            for c in content
        )
```

**When to Use:** Multi-platform rendering, database drivers, notification channels.

---

### 8. Composite

**Intent:** Compose objects into tree structures; treat individual objects and compositions uniformly.

**Pythonic Approach:** Use a common base class or Protocol, with composites holding a list of children.

```python
from __future__ import annotations

class FileSystemItem(ABC):
    @abstractmethod
    def size(self) -> int: ...
    
    @abstractmethod
    def display(self, indent: int = 0) -> str: ...

class File(FileSystemItem):
    def __init__(self, name: str, size: int):
        self.name = name
        self._size = size
    
    def size(self) -> int:
        return self._size

class Directory(FileSystemItem):
    def __init__(self, name: str):
        self.name = name
        self.children: list[FileSystemItem] = []
    
    def size(self) -> int:
        return sum(child.size() for child in self.children)
    
    def add(self, item: FileSystemItem) -> None:
        self.children.append(item)
```

**When to Use:** File systems, UI widget trees, organizational hierarchies, menu structures.

---

### 9. Decorator

**Intent:** Attach additional responsibilities to an object dynamically.

**Pythonic Approach:** Python has **two** kinds of decorators, and they're both incredibly powerful.

```python
# 1. Python @decorator syntax (function decorators)
import functools
import time

def timing(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        start = time.perf_counter()
        result = func(*args, **kwargs)
        elapsed = time.perf_counter() - start
        print(f"{func.__name__} took {elapsed:.4f}s")
        return result
    return wrapper

@timing
def slow_function():
    time.sleep(1)

# 2. Classical OOP Decorator (wrapping objects)
class LoggingDataSource:
    def __init__(self, source: DataSource):
        self._source = source
    
    def read(self) -> str:
        data = self._source.read()
        print(f"Read {len(data)} bytes")
        return data
    
    def write(self, data: str) -> None:
        print(f"Writing {len(data)} bytes")
        self._source.write(data)

# Stack decorators
source = LoggingDataSource(EncryptionDataSource(FileDataSource("data.txt")))
```

**Python-Specific:**
- `@decorator` syntax is a first-class language feature
- `functools.wraps` preserves the original function's metadata
- Decorators can take arguments: `@retry(max_attempts=3)`
- Class decorators exist too: `@dataclass`, `@total_ordering`

**The most "Pythonic" pattern** — it's literally built into the language syntax.

---

### 10. Facade

**Intent:** Provide a simplified interface to a complex subsystem.

```python
class VideoConverter:
    """Facade that simplifies video conversion."""
    
    def __init__(self):
        self._codec = CodecFactory()
        self._compressor = BitrateCompressor()
        self._mixer = AudioMixer()
    
    def convert(self, filename: str, format: str) -> str:
        """One simple method hides all the complexity."""
        source = self._codec.extract(filename)
        compressed = self._compressor.compress(source)
        audio = self._mixer.normalize(source)
        return self._codec.encode(compressed, audio, format)
```

**When to Use:** Library wrappers, API clients, complex subsystem simplification.

---

### 11. Flyweight

**Intent:** Use sharing to support large numbers of fine-grained objects efficiently.

**Pythonic Approach:** Use `__slots__` to reduce memory, and a factory dict for caching.

```python
class CharacterStyle:
    """Flyweight — shared formatting data."""
    __slots__ = ('font', 'size', 'color')
    
    _cache: dict[tuple, "CharacterStyle"] = {}
    
    def __new__(cls, font: str, size: int, color: str):
        key = (font, size, color)
        if key not in cls._cache:
            instance = super().__new__(cls)
            instance.font = font
            instance.size = size
            instance.color = color
            cls._cache[key] = instance
        return cls._cache[key]
```

**Python-Specific:**
- `__slots__` reduces per-instance memory by eliminating `__dict__`
- `functools.lru_cache` is a built-in flyweight for function results
- `sys.intern()` interns strings (string flyweight)
- `int` objects for -5 to 256 are pre-cached by CPython

**When to Use:** Text editors (character formatting), games (particles, tiles), large datasets with repeated objects.

---

### 12. Proxy

**Intent:** Provide a surrogate to control access to another object.

**Pythonic Approach:** Use `__getattr__` for transparent delegation, or explicit method forwarding.

```python
class CachingProxy:
    """Caching proxy using __getattr__ for transparent delegation."""
    
    def __init__(self, service):
        self._service = service
        self._cache: dict[str, Any] = {}
    
    def get_data(self, key: str) -> Any:
        if key not in self._cache:
            self._cache[key] = self._service.get_data(key)
        return self._cache[key]
    
    def __getattr__(self, name):
        """Forward any unknown method to the real service."""
        return getattr(self._service, name)

# Lazy proxy using descriptors
class LazyProperty:
    """Descriptor that computes value on first access."""
    
    def __init__(self, func):
        self.func = func
        self.attr_name = f"_lazy_{func.__name__}"
    
    def __get__(self, obj, objtype=None):
        if obj is None:
            return self
        if not hasattr(obj, self.attr_name):
            setattr(obj, self.attr_name, self.func(obj))
        return getattr(obj, self.attr_name)
```

**Python-Specific:**
- `__getattr__` enables transparent proxying
- Descriptors (`__get__`, `__set__`) for attribute-level proxying
- `@property` is a built-in proxy for attribute access
- `functools.cached_property` — built-in lazy proxy

---

## Behavioral Patterns

### 13. Chain of Responsibility

**Intent:** Pass requests along a chain of handlers.

```python
from __future__ import annotations

class Handler(ABC):
    def __init__(self):
        self._next: Handler | None = None
    
    def set_next(self, handler: Handler) -> Handler:
        self._next = handler
        return handler
    
    def handle(self, request: dict) -> str | None:
        if self._next:
            return self._next.handle(request)
        return None

class AuthHandler(Handler):
    def handle(self, request: dict) -> str | None:
        if not request.get("token"):
            return "401 Unauthorized"
        return super().handle(request)
```

**Python Alternative:** A list of handlers with a loop is often simpler:
```python
handlers = [auth_check, rate_limit, validate, process]
for handler in handlers:
    result = handler(request)
    if result is not None:
        return result
```

---

### 14. Command

**Intent:** Encapsulate a request as an object.

**Pythonic Approach:** For simple commands, use callables. For undo support, use classes.

```python
# Closure-based (most Pythonic for simple commands)
def make_save_command(editor, filename):
    def execute():
        editor.save(filename)
    return execute

# Class-based (when you need undo/redo)
@dataclass
class InsertCommand:
    editor: Editor
    text: str
    position: int
    
    def execute(self) -> None:
        self.editor.insert(self.text, self.position)
    
    def undo(self) -> None:
        self.editor.delete(self.position, len(self.text))
```

**Python-Specific:** Any callable works as a command — functions, lambdas, bound methods, objects with `__call__`.

---

### 15. Interpreter

**Intent:** Define a grammar and an interpreter for a language.

```python
class Expression(ABC):
    @abstractmethod
    def interpret(self, context: dict[str, int]) -> int: ...

@dataclass
class Number(Expression):
    value: int
    
    def interpret(self, context: dict[str, int]) -> int:
        return self.value

@dataclass
class Add(Expression):
    left: Expression
    right: Expression
    
    def interpret(self, context: dict[str, int]) -> int:
        return self.left.interpret(context) + self.right.interpret(context)

@dataclass  
class Variable(Expression):
    name: str
    
    def interpret(self, context: dict[str, int]) -> int:
        return context[self.name]
```

**Python Alternative:** For simple DSLs, `eval()` with restricted globals. For complex grammars, use `lark`, `ply`, or `pyparsing`.

---

### 16. Iterator

**Intent:** Access elements of a collection sequentially.

**Pythonic Approach:** Python's iterator protocol (`__iter__` + `__next__`) and generators make this trivially easy.

```python
# Generator (simplest custom iterator)
def fibonacci(limit: int):
    a, b = 0, 1
    while a < limit:
        yield a
        a, b = b, a + b

for n in fibonacci(100):
    print(n)

# Iterator protocol (for stateful iteration)
class DatabaseCursor:
    def __init__(self, query: str, batch_size: int = 100):
        self.query = query
        self.batch_size = batch_size
        self._offset = 0
    
    def __iter__(self):
        return self
    
    def __next__(self):
        batch = db.execute(self.query, offset=self._offset, limit=self.batch_size)
        if not batch:
            raise StopIteration
        self._offset += self.batch_size
        return batch
```

**Python-Specific:**
- `yield` makes any function a generator (lazy iterator)
- Generator expressions: `(x**2 for x in range(10))`
- `itertools` module — batteries-included iterator tools
- `for` loop uses iterator protocol automatically
- `__iter__` + `__next__` for custom objects

**The most "invisible" pattern** — Python's `for` loop, comprehensions, and generators mean you're using iterators constantly without thinking about it.

---

### 17. Mediator

**Intent:** Define an object that encapsulates how a set of objects interact.

```python
class ChatRoom:
    def __init__(self):
        self._users: list[User] = []
    
    def add_user(self, user: "User") -> None:
        self._users.append(user)
        user.room = self
    
    def send(self, message: str, sender: "User") -> None:
        for user in self._users:
            if user != sender:
                user.receive(message, sender.name)

class User:
    def __init__(self, name: str):
        self.name = name
        self.room: ChatRoom | None = None
    
    def send(self, message: str) -> None:
        if self.room:
            self.room.send(message, self)
    
    def receive(self, message: str, from_name: str) -> None:
        print(f"[{self.name}] {from_name}: {message}")
```

**When to Use:** Chat systems, form validation (fields depend on each other), air traffic control, event buses.

---

### 18. Memento

**Intent:** Capture and restore an object's internal state.

```python
@dataclass(frozen=True)
class EditorMemento:
    """Immutable snapshot. frozen=True prevents accidental modification."""
    content: str
    cursor_pos: int
    selection: tuple[int, int] | None = None

class Editor:
    def __init__(self):
        self.content = ""
        self.cursor_pos = 0
    
    def save(self) -> EditorMemento:
        return EditorMemento(content=self.content, cursor_pos=self.cursor_pos)
    
    def restore(self, memento: EditorMemento) -> None:
        self.content = memento.content
        self.cursor_pos = memento.cursor_pos

class History:
    def __init__(self):
        self._snapshots: list[EditorMemento] = []
    
    def push(self, memento: EditorMemento) -> None:
        self._snapshots.append(memento)
    
    def pop(self) -> EditorMemento | None:
        return self._snapshots.pop() if self._snapshots else None
```

**Python-Specific:** `frozen=True` dataclasses are perfect for immutable mementos. `copy.deepcopy()` for complex state.

---

### 19. Observer

**Intent:** Define a one-to-many dependency — when one object changes, all dependents are notified.

```python
from collections import defaultdict

class EventEmitter:
    def __init__(self):
        self._listeners: dict[str, list[Callable]] = defaultdict(list)
    
    def on(self, event: str, callback: Callable) -> None:
        self._listeners[event].append(callback)
    
    def off(self, event: str, callback: Callable) -> None:
        self._listeners[event].remove(callback)
    
    def emit(self, event: str, *args, **kwargs) -> None:
        for callback in self._listeners[event]:
            callback(*args, **kwargs)

# Usage
emitter = EventEmitter()
emitter.on("user:login", lambda user: print(f"Welcome {user}!"))
emitter.on("user:login", lambda user: send_email(user))
emitter.emit("user:login", "Alice")
```

**Python-Specific:**
- Callbacks are just callables (functions, lambdas, methods)
- `property` setter can trigger notifications
- `asyncio` for async observers
- `signal` library for Django-style signals

---

### 20. State

**Intent:** Allow an object to change behavior when its state changes.

```python
class State(ABC):
    @abstractmethod
    def handle(self, context: "Context") -> None: ...

class IdleState(State):
    def handle(self, context: "Context") -> None:
        print("Starting processing...")
        context.state = ProcessingState()

class ProcessingState(State):
    def handle(self, context: "Context") -> None:
        print("Processing complete.")
        context.state = CompletedState()

class CompletedState(State):
    def handle(self, context: "Context") -> None:
        print("Already completed. Resetting...")
        context.state = IdleState()

class Context:
    def __init__(self):
        self.state: State = IdleState()
    
    def request(self) -> None:
        self.state.handle(self)
```

**Python Alternative:** For simple state machines, use `match/case` (Python 3.10+):
```python
match self.state:
    case "idle": self.start_processing()
    case "processing": self.complete()
    case "completed": self.reset()
```

---

### 21. Strategy

**Intent:** Define a family of interchangeable algorithms.

**Pythonic Approach:** Functions ARE strategies. No classes needed.

```python
# Functions as strategies (most Pythonic)
def bubble_sort(data: list) -> list:
    # ... implementation
    return sorted_data

def quick_sort(data: list) -> list:
    # ... implementation  
    return sorted_data

def process(data: list, strategy: Callable[[list], list]) -> list:
    return strategy(data)

# Usage
result = process(my_data, quick_sort)

# Even simpler with lambdas
sort_by_name = lambda users: sorted(users, key=lambda u: u.name)
sort_by_age = lambda users: sorted(users, key=lambda u: u.age)
```

**Python-Specific:**
- `sorted(key=...)` is Strategy pattern in action
- `map(func, iterable)` — func is the strategy
- Functions, lambdas, and `functools.partial` all serve as strategies
- Use classes only when strategies have state or configuration

**This pattern is essentially invisible in Python** — you're using it every time you pass a function as an argument.

---

### 22. Template Method

**Intent:** Define an algorithm skeleton, deferring some steps to subclasses.

**Pythonic Approach:** ABC with abstract methods for variable steps, concrete methods for the skeleton.

```python
class DataPipeline(ABC):
    def run(self) -> list[dict]:
        """Template method — the algorithm skeleton."""
        raw = self.extract()
        cleaned = [self.transform(item) for item in raw]
        valid = [item for item in cleaned if self.validate(item)]
        self.load(valid)
        return valid
    
    @abstractmethod
    def extract(self) -> list[dict]: ...
    
    @abstractmethod
    def transform(self, item: dict) -> dict: ...
    
    def validate(self, item: dict) -> bool:
        """Hook — override for custom validation."""
        return True
    
    @abstractmethod
    def load(self, items: list[dict]) -> None: ...

class CSVPipeline(DataPipeline):
    def extract(self) -> list[dict]:
        return read_csv("data.csv")
    
    def transform(self, item: dict) -> dict:
        return {k: v.strip() for k, v in item.items()}
    
    def load(self, items: list[dict]) -> None:
        write_to_db(items)
```

**Python Alternative:** Higher-order functions:
```python
def run_pipeline(extract, transform, validate, load):
    raw = extract()
    cleaned = [transform(item) for item in raw]
    valid = [item for item in cleaned if validate(item)]
    load(valid)
```

---

### 23. Visitor

**Intent:** Define new operations without changing the element classes.

```python
from __future__ import annotations

class Visitor(ABC):
    @abstractmethod
    def visit_heading(self, heading: Heading) -> None: ...
    
    @abstractmethod
    def visit_paragraph(self, paragraph: Paragraph) -> None: ...
    
    @abstractmethod
    def visit_image(self, image: Image) -> None: ...

class Node(ABC):
    @abstractmethod
    def accept(self, visitor: Visitor) -> None: ...

@dataclass
class Heading(Node):
    level: int
    text: str
    
    def accept(self, visitor: Visitor) -> None:
        visitor.visit_heading(self)

class HtmlExporter(Visitor):
    def __init__(self):
        self.output: list[str] = []
    
    def visit_heading(self, h: Heading) -> None:
        self.output.append(f"<h{h.level}>{h.text}</h{h.level}>")
    
    def visit_paragraph(self, p: Paragraph) -> None:
        self.output.append(f"<p>{p.text}</p>")
    
    def visit_image(self, img: Image) -> None:
        self.output.append(f'<img src="{img.url}" alt="{img.alt}" />')
```

**Python Alternative:** `functools.singledispatch` for type-based dispatch without visitor ceremony:
```python
from functools import singledispatch

@singledispatch
def export_html(node):
    raise NotImplementedError(f"No handler for {type(node)}")

@export_html.register
def _(node: Heading) -> str:
    return f"<h{node.level}>{node.text}</h{node.level}>"

@export_html.register
def _(node: Paragraph) -> str:
    return f"<p>{node.text}</p>"
```

**Python-Specific:**
- `singledispatch` is a built-in visitor alternative
- `match/case` with structural pattern matching (Python 3.10+) is even more powerful
- `isinstance()` checks for simple cases

---

## Pattern Comparison Table

| Pattern | Category | Python Idiom | Simplification | Frequency |
|---------|----------|-------------|----------------|-----------|
| Abstract Factory | Creational | ABC / class as factory | Moderate | Low |
| Builder | Creational | dataclasses / `**kwargs` | **High** | Medium |
| Factory Method | Creational | `@classmethod` / dict dispatch | Moderate | High |
| Prototype | Creational | `copy.deepcopy()` | **High** | Low |
| Singleton | Creational | Module instance / metaclass | **High** | Low |
| Adapter | Structural | Duck typing / Protocol | Moderate | High |
| Bridge | Structural | Composition | Low | Medium |
| Composite | Structural | ABC + list | Low | Medium |
| Decorator | Structural | `@decorator` syntax | **Built-in** | **Very High** |
| Facade | Structural | Class composition | Low | High |
| Flyweight | Structural | `__slots__` / `lru_cache` | Moderate | Low |
| Proxy | Structural | `__getattr__` / descriptors | Moderate | Medium |
| Chain of Responsibility | Behavioral | Handler list + loop | Moderate | Medium |
| Command | Behavioral | Callables / closures | **High** | Medium |
| Interpreter | Behavioral | AST + ABC | Low | Low |
| Iterator | Behavioral | `yield` / generators | **Built-in** | **Very High** |
| Mediator | Behavioral | Event emitter | Low | Medium |
| Memento | Behavioral | `frozen` dataclass / deepcopy | Moderate | Low |
| Observer | Behavioral | Callbacks / signals | Moderate | High |
| State | Behavioral | ABC + context / match-case | Low | Medium |
| Strategy | Behavioral | First-class functions | **Invisible** | **Very High** |
| Template Method | Behavioral | ABC / higher-order functions | Moderate | Medium |
| Visitor | Behavioral | `singledispatch` / match-case | **High** | Low |

## Patterns That Python Makes Unnecessary

1. **Strategy** — passing functions IS the Strategy pattern
2. **Command** (simple) — any callable is a command
3. **Iterator** — `yield` and generators handle everything
4. **Decorator** — `@decorator` is a language feature
5. **Singleton** — modules are singletons
6. **Builder** (simple) — `dataclasses` with defaults

## Python-Specific Superpowers

- **Metaclasses** — programmatic class creation (Singleton, Registry, ORM)
- **Descriptors** — attribute-level behavior customization (Proxy, Observer)
- **`__dunder__` methods** — integrate patterns with Python syntax (`__iter__`, `__getattr__`, `__call__`)
- **`@property`** — built-in proxy for attributes
- **`functools`** — `lru_cache`, `singledispatch`, `wraps`, `partial`
- **Context managers** — `with` statement for resource patterns
- **Type hints + Protocol** — structural subtyping without inheritance

## Further Reading

- [Python Design Patterns](https://python-patterns.guide/) — Brandon Rhodes' comprehensive guide
- [Fluent Python](https://www.oreilly.com/library/view/fluent-python-2nd/9781492056348/) — Luciano Ramalho
- [Peter Norvig — Design Patterns in Dynamic Languages](https://norvig.com/design-patterns/) — the classic talk
- [PEP 3119 — ABCs](https://peps.python.org/pep-3119/)
- [PEP 544 — Protocols](https://peps.python.org/pep-0544/)

---

*Each pattern implementation can be found in its respective directory and run with `python3 main.py`.*
