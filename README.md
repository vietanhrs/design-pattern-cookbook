# 🍳 Design Pattern Cookbook

A comprehensive collection of **Gang of Four (GoF) design patterns** implemented in multiple languages with clear explanations, real-world examples, and idiomatic code.

## Languages

| Language | Directory | Patterns |
|----------|-----------|----------|
| 🟦 TypeScript | [`typescript/`](./typescript/) | 23 GoF patterns |
| 🦀 Rust | [`rust/`](./rust/) | 23 GoF patterns |
| 🐹 Go | [`go/`](./go/) | 23 GoF patterns |
| 🐍 Python | [`python/`](./python/) | 23 GoF patterns |

## Pattern Categories

### Creational Patterns (5)
> How objects are created

| Pattern | Description |
|---------|-------------|
| **Abstract Factory** | Create families of related objects without specifying concrete classes |
| **Builder** | Construct complex objects step by step |
| **Factory Method** | Define an interface for creating objects, let subclasses decide which class to instantiate |
| **Prototype** | Create new objects by cloning existing ones |
| **Singleton** | Ensure a class has only one instance with a global access point |

### Structural Patterns (7)
> How objects are composed

| Pattern | Description |
|---------|-------------|
| **Adapter** | Convert the interface of a class into another interface clients expect |
| **Bridge** | Separate an abstraction from its implementation |
| **Composite** | Compose objects into tree structures to represent part-whole hierarchies |
| **Decorator** | Attach additional responsibilities to objects dynamically |
| **Facade** | Provide a unified interface to a set of interfaces in a subsystem |
| **Flyweight** | Use sharing to support large numbers of fine-grained objects efficiently |
| **Proxy** | Provide a surrogate or placeholder for another object to control access |

### Behavioral Patterns (11)
> How objects communicate

| Pattern | Description |
|---------|-------------|
| **Chain of Responsibility** | Pass requests along a chain of handlers |
| **Command** | Encapsulate a request as an object |
| **Interpreter** | Define a grammar and an interpreter for a language |
| **Iterator** | Provide a way to access elements of a collection sequentially |
| **Mediator** | Define an object that encapsulates how a set of objects interact |
| **Memento** | Capture and restore an object's internal state |
| **Observer** | Define a one-to-many dependency between objects |
| **State** | Allow an object to alter its behavior when its internal state changes |
| **Strategy** | Define a family of algorithms, encapsulate each one, and make them interchangeable |
| **Template Method** | Define the skeleton of an algorithm, deferring some steps to subclasses |
| **Visitor** | Define a new operation without changing the classes of the elements on which it operates |

## Structure

Each language directory follows the same structure:

```
<language>/
├── README.md                    # Language-specific guide & pattern knowledge
├── creational/
│   ├── abstract-factory/
│   │   └── main.<ext>          # Implementation + example usage
│   ├── builder/
│   ├── factory-method/
│   ├── prototype/
│   └── singleton/
├── structural/
│   ├── adapter/
│   ├── bridge/
│   ├── composite/
│   ├── decorator/
│   ├── facade/
│   ├── flyweight/
│   └── proxy/
└── behavioral/
    ├── chain-of-responsibility/
    ├── command/
    ├── interpreter/
    ├── iterator/
    ├── mediator/
    ├── memento/
    ├── observer/
    ├── state/
    ├── strategy/
    ├── template-method/
    └── visitor/
```

## Philosophy

- **Idiomatic code** — Each pattern is written the way a native developer of that language would write it, not a direct translation from Java
- **Runnable examples** — Every implementation includes a `main` function with example usage
- **Real-world scenarios** — Examples use practical domains (not just `Shape` and `Animal`)
- **Clear documentation** — Each language has its own README explaining patterns in context

## Author

**Trần Việt Anh** ([@anh.tv](https://git.teko.vn/anh.tv))

## License

MIT
