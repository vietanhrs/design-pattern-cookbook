// Iterator — Custom Collection Traversal
//
// Problem: A configuration management system stores settings in a
// hierarchical tree. Consumers need to iterate over leaf settings
// in depth-first or breadth-first order, and compose that iteration
// with standard filtering, mapping, and collection adapters.
//
// Rust angle: Implementing std::iter::Iterator gives your type the full
// adapter ecosystem (map, filter, take, chain, collect …) for free.
// A borrowing iterator requires explicit lifetime annotations. The
// stack-based DFS iterator avoids collecting into a Vec first — it
// is lazy and allocates only the traversal stack.

use std::collections::VecDeque;

// ── Config Tree ─────────────────────────────────────────────────────────────

#[derive(Debug, Clone)]
pub enum ConfigValue {
    Str(String),
    Int(i64),
    Float(f64),
    Bool(bool),
}

impl std::fmt::Display for ConfigValue {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            ConfigValue::Str(s)   => write!(f, "{s:?}"),
            ConfigValue::Int(n)   => write!(f, "{n}"),
            ConfigValue::Float(x) => write!(f, "{x}"),
            ConfigValue::Bool(b)  => write!(f, "{b}"),
        }
    }
}

#[derive(Debug, Clone)]
pub enum ConfigNode {
    Leaf    { key: String, value: ConfigValue },
    Section { name: String, children: Vec<ConfigNode> },
}

impl ConfigNode {
    pub fn leaf(key: &str, value: ConfigValue) -> Self {
        ConfigNode::Leaf { key: key.to_string(), value }
    }

    pub fn section(name: &str, children: Vec<ConfigNode>) -> Self {
        ConfigNode::Section { name: name.to_string(), children }
    }

    pub fn dfs(&self) -> DfsIter<'_> { DfsIter::new(self) }
    pub fn bfs(&self) -> BfsIter<'_> { BfsIter::new(self) }
}

// ── Depth-First (stack-based, lazy) ────────────────────────────────────────

pub struct DfsIter<'a> {
    stack: Vec<(&'a ConfigNode, String)>,
}

impl<'a> DfsIter<'a> {
    fn new(root: &'a ConfigNode) -> Self {
        Self { stack: vec![(root, String::new())] }
    }
}

impl<'a> Iterator for DfsIter<'a> {
    type Item = (String, &'a ConfigValue);

    fn next(&mut self) -> Option<Self::Item> {
        while let Some((node, prefix)) = self.stack.pop() {
            match node {
                ConfigNode::Leaf { key, value } => {
                    let path = if prefix.is_empty() {
                        key.clone()
                    } else {
                        format!("{prefix}.{key}")
                    };
                    return Some((path, value));
                }
                ConfigNode::Section { name, children } => {
                    let new_prefix = if prefix.is_empty() {
                        name.clone()
                    } else {
                        format!("{prefix}.{name}")
                    };
                    // Reverse so the first child is on top of the stack.
                    for child in children.iter().rev() {
                        self.stack.push((child, new_prefix.clone()));
                    }
                }
            }
        }
        None
    }
}

// ── Breadth-First (queue-based, lazy) ──────────────────────────────────────

pub struct BfsIter<'a> {
    queue: VecDeque<(&'a ConfigNode, String)>,
}

impl<'a> BfsIter<'a> {
    fn new(root: &'a ConfigNode) -> Self {
        let mut queue = VecDeque::new();
        queue.push_back((root, String::new()));
        Self { queue }
    }
}

impl<'a> Iterator for BfsIter<'a> {
    type Item = (String, &'a ConfigValue);

    fn next(&mut self) -> Option<Self::Item> {
        while let Some((node, prefix)) = self.queue.pop_front() {
            match node {
                ConfigNode::Leaf { key, value } => {
                    let path = if prefix.is_empty() {
                        key.clone()
                    } else {
                        format!("{prefix}.{key}")
                    };
                    return Some((path, value));
                }
                ConfigNode::Section { name, children } => {
                    let new_prefix = if prefix.is_empty() {
                        name.clone()
                    } else {
                        format!("{prefix}.{name}")
                    };
                    for child in children {
                        self.queue.push_back((child, new_prefix.clone()));
                    }
                }
            }
        }
        None
    }
}

// ── Fibonacci Iterator ──────────────────────────────────────────────────────
// A stateful iterator that generates values purely from internal state.

pub struct Fibonacci {
    curr: u64,
    next: u64,
}

impl Fibonacci {
    pub fn new() -> Self { Fibonacci { curr: 0, next: 1 } }
}

impl Iterator for Fibonacci {
    type Item = u64;

    fn next(&mut self) -> Option<u64> {
        let val = self.curr;
        let new_next = self.curr.saturating_add(self.next);
        self.curr = self.next;
        self.next = new_next;
        Some(val) // infinite — caller must use .take(n) or .take_while(...)
    }
}

// ── StepRange Iterator ──────────────────────────────────────────────────────
// A range iterator with configurable step (positive or negative).

pub struct StepRange {
    current: i64,
    end: i64,
    step: i64,
}

impl StepRange {
    pub fn new(start: i64, end: i64, step: i64) -> Self {
        assert!(step != 0, "step must not be zero");
        StepRange { current: start, end, step }
    }
}

impl Iterator for StepRange {
    type Item = i64;

    fn next(&mut self) -> Option<i64> {
        let in_range = if self.step > 0 {
            self.current < self.end
        } else {
            self.current > self.end
        };
        if !in_range { return None; }
        let val = self.current;
        self.current = self.current.saturating_add(self.step);
        Some(val)
    }
}

// ── Binary Search Tree — borrowing iterator ────────────────────────────────
// Demonstrates a stack-based in-order traversal that borrows the tree.

struct BstNode<T> {
    value: T,
    left:  Option<Box<BstNode<T>>>,
    right: Option<Box<BstNode<T>>>,
}

pub struct Bst<T: Ord> {
    root: Option<Box<BstNode<T>>>,
}

impl<T: Ord> Bst<T> {
    pub fn new() -> Self { Bst { root: None } }

    pub fn insert(&mut self, value: T) {
        fn ins<T: Ord>(node: &mut Option<Box<BstNode<T>>>, value: T) {
            match node {
                None => *node = Some(Box::new(BstNode { value, left: None, right: None })),
                Some(n) => {
                    if value < n.value { ins(&mut n.left, value); }
                    else if value > n.value { ins(&mut n.right, value); }
                }
            }
        }
        ins(&mut self.root, value);
    }

    pub fn iter(&self) -> BstIter<'_, T> {
        let mut iter = BstIter { stack: Vec::new() };
        iter.push_left_spine(self.root.as_deref());
        iter
    }
}

pub struct BstIter<'a, T> {
    stack: Vec<&'a BstNode<T>>,
}

impl<'a, T> BstIter<'a, T> {
    fn push_left_spine(&mut self, mut node: Option<&'a BstNode<T>>) {
        while let Some(n) = node {
            self.stack.push(n);
            node = n.left.as_deref();
        }
    }
}

impl<'a, T: Ord> Iterator for BstIter<'a, T> {
    type Item = &'a T;

    fn next(&mut self) -> Option<&'a T> {
        let node = self.stack.pop()?;
        self.push_left_spine(node.right.as_deref());
        Some(&node.value)
    }
}

fn main() {
    println!("=== Iterator Pattern: Custom Collection Traversal ===\n");

    // ── Config tree demo ─────────────────────────────────────────────────
    let config = ConfigNode::section("app", vec![
        ConfigNode::section("database", vec![
            ConfigNode::leaf("host",      ConfigValue::Str("db.prod.example.com".into())),
            ConfigNode::leaf("port",      ConfigValue::Int(5432)),
            ConfigNode::leaf("pool_size", ConfigValue::Int(20)),
            ConfigNode::leaf("ssl",       ConfigValue::Bool(true)),
        ]),
        ConfigNode::section("cache", vec![
            ConfigNode::leaf("host",     ConfigValue::Str("redis.prod.example.com".into())),
            ConfigNode::leaf("port",     ConfigValue::Int(6379)),
            ConfigNode::leaf("ttl_secs", ConfigValue::Int(300)),
        ]),
        ConfigNode::section("server", vec![
            ConfigNode::leaf("port",          ConfigValue::Int(8080)),
            ConfigNode::leaf("workers",        ConfigValue::Int(8)),
            ConfigNode::leaf("max_upload_mb",  ConfigValue::Float(100.0)),
            ConfigNode::leaf("debug",          ConfigValue::Bool(false)),
        ]),
    ]);

    println!("--- Depth-first traversal ---");
    for (path, value) in config.dfs() {
        println!("  {path:<35} = {value}");
    }

    println!("\n--- Breadth-first traversal ---");
    for (path, value) in config.bfs() {
        println!("  {path:<35} = {value}");
    }

    println!("\n--- Iterator adapters: integer settings only ---");
    let int_keys: Vec<String> = config.dfs()
        .filter(|(_, v)| matches!(v, ConfigValue::Int(_)))
        .map(|(path, v)| format!("{path} = {v}"))
        .collect();
    for s in &int_keys { println!("  {s}"); }

    println!("\n--- Count all settings ---");
    let count = config.dfs().count();
    println!("  Total leaf settings: {count}");

    // ── Fibonacci demo ───────────────────────────────────────────────────
    println!("\n--- Fibonacci: first 12 values ---");
    let fibs: Vec<u64> = Fibonacci::new().take(12).collect();
    println!("  {fibs:?}");

    println!("\n--- Fibonacci: even numbers under 1000 ---");
    let even_fibs: Vec<u64> = Fibonacci::new()
        .take_while(|&n| n < 1000)
        .filter(|n| n % 2 == 0)
        .collect();
    println!("  {even_fibs:?}");

    println!("\n--- Fibonacci: sum of first 10 ---");
    let sum: u64 = Fibonacci::new().take(10).sum();
    println!("  sum = {sum}");

    // ── StepRange demo ───────────────────────────────────────────────────
    println!("\n--- StepRange: 0..20 step 3 ---");
    let steps: Vec<i64> = StepRange::new(0, 20, 3).collect();
    println!("  {steps:?}");

    println!("\n--- StepRange: countdown 10..0 step -2 ---");
    let countdown: Vec<i64> = StepRange::new(10, 0, -2).collect();
    println!("  {countdown:?}");

    println!("\n--- StepRange: squares via map ---");
    let squares: Vec<i64> = StepRange::new(1, 6, 1).map(|n| n * n).collect();
    println!("  {squares:?}");

    // ── BST in-order iterator ────────────────────────────────────────────
    println!("\n--- BST in-order iteration ---");
    let mut bst: Bst<i32> = Bst::new();
    for n in [5, 3, 7, 1, 4, 6, 8, 2] { bst.insert(n); }

    let sorted: Vec<&i32> = bst.iter().collect();
    println!("  Inserted: [5, 3, 7, 1, 4, 6, 8, 2]");
    println!("  In-order: {sorted:?}");

    let evens: Vec<&&i32> = bst.iter().filter(|&&n| n % 2 == 0).collect();
    let evens_vals: Vec<i32> = bst.iter().filter(|&&n| n % 2 == 0).copied().collect();
    println!("  Evens   : {evens_vals:?}");
    let _ = evens; // silence unused warning
}
