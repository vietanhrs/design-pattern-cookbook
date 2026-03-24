// Composite Pattern — File System & Backup Calculator
//
// Problem: A file system has files (leaves) and directories (composites) that
// contain other files/directories. Operations like "total size", "file count",
// "find files", "list tree" should work uniformly on both.
//
// Rust angle: Rust has no inheritance, so the classic OOP "Component" base class
// becomes a trait. Directories hold Vec<Box<dyn FsNode>> — owned, heap-allocated
// children. This gives a recursive ownership tree where each parent owns its
// children, which is exactly what the ownership model is designed for.

use std::fmt;
use std::collections::HashSet;

// ── Component trait ───────────────────────────────────────────────────────────

pub trait FsNode: fmt::Display {
    fn name(&self) -> &str;
    fn size_bytes(&self) -> u64;
    fn file_count(&self) -> usize;
    fn is_directory(&self) -> bool;
    fn depth_first(&self, visitor: &mut dyn FnMut(&dyn FsNode, usize), depth: usize);

    // Search for files matching a predicate
    fn find(&self, predicate: &dyn Fn(&dyn FsNode) -> bool) -> Vec<String>;
}

// ── Leaf: File ────────────────────────────────────────────────────────────────

pub struct File {
    name: String,
    size: u64,
    extension: String,
    permissions: FilePermissions,
}

#[derive(Debug, Clone)]
pub struct FilePermissions {
    pub readable: bool,
    pub writable: bool,
    pub executable: bool,
}

impl FilePermissions {
    fn rwx(&self) -> String {
        format!(
            "{}{}{}",
            if self.readable { "r" } else { "-" },
            if self.writable { "w" } else { "-" },
            if self.executable { "x" } else { "-" },
        )
    }
}

impl File {
    pub fn new(name: &str, size: u64) -> Self {
        let ext = name.rsplit('.').next().unwrap_or("").to_string();
        File {
            name: name.to_string(),
            size,
            extension: ext,
            permissions: FilePermissions { readable: true, writable: true, executable: false },
        }
    }

    pub fn executable(mut self) -> Self {
        self.permissions.executable = true;
        self
    }
}

impl FsNode for File {
    fn name(&self) -> &str { &self.name }
    fn size_bytes(&self) -> u64 { self.size }
    fn file_count(&self) -> usize { 1 }
    fn is_directory(&self) -> bool { false }

    fn depth_first(&self, visitor: &mut dyn FnMut(&dyn FsNode, usize), depth: usize) {
        visitor(self, depth);
    }

    fn find(&self, predicate: &dyn Fn(&dyn FsNode) -> bool) -> Vec<String> {
        if predicate(self) { vec![self.name.clone()] } else { vec![] }
    }
}

impl fmt::Display for File {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{} ({} bytes) [{}]", self.name, self.size, self.permissions.rwx())
    }
}

// ── Composite: Directory ──────────────────────────────────────────────────────
// Owns all children via Vec<Box<dyn FsNode>>. Rust's ownership ensures
// the directory tree can be traversed safely and children are freed with parent.

pub struct Directory {
    name: String,
    // Owned children — no reference counting needed; parent owns children.
    children: Vec<Box<dyn FsNode>>,
}

impl Directory {
    pub fn new(name: &str) -> Self {
        Directory { name: name.to_string(), children: Vec::new() }
    }

    /// Add a child node (file or subdirectory). Takes ownership.
    pub fn add(&mut self, node: Box<dyn FsNode>) -> &mut Self {
        self.children.push(node);
        self
    }

    pub fn dir_count(&self) -> usize {
        self.children.iter()
            .filter(|c| c.is_directory())
            .count()
            + self.children.iter()
                .filter_map(|c| if c.is_directory() {
                    // This is a simplification; full impl would downcast
                    Some(0usize)
                } else { None })
                .sum::<usize>()
    }
}

impl FsNode for Directory {
    fn name(&self) -> &str { &self.name }

    // Recursively sums all children — uniform with File::size_bytes()
    fn size_bytes(&self) -> u64 {
        self.children.iter().map(|c| c.size_bytes()).sum()
    }

    fn file_count(&self) -> usize {
        self.children.iter().map(|c| c.file_count()).sum()
    }

    fn is_directory(&self) -> bool { true }

    fn depth_first(&self, visitor: &mut dyn FnMut(&dyn FsNode, usize), depth: usize) {
        visitor(self, depth);
        for child in &self.children {
            child.depth_first(visitor, depth + 1);
        }
    }

    fn find(&self, predicate: &dyn Fn(&dyn FsNode) -> bool) -> Vec<String> {
        let mut results = Vec::new();
        if predicate(self) {
            results.push(self.name.clone());
        }
        for child in &self.children {
            let mut sub = child.find(predicate);
            // Prefix with directory name for full path
            for r in &mut sub { *r = format!("{}/{}", self.name, r); }
            results.extend(sub);
        }
        results
    }
}

impl fmt::Display for Directory {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}/ ({} files, {} bytes)", self.name, self.file_count(), self.size_bytes())
    }
}

// ── Operations that work uniformly on any FsNode ──────────────────────────────

fn print_tree(node: &dyn FsNode) {
    node.depth_first(&mut |n, depth| {
        let indent = "  ".repeat(depth);
        let icon = if n.is_directory() { "📁" } else { "📄" };
        println!("{}{} {}", indent, icon, n);
    }, 0);
}

fn size_report(node: &dyn FsNode) {
    println!("\n--- Size Report: {} ---", node.name());
    println!("  Total size  : {} bytes ({:.2} MB)", node.size_bytes(), node.size_bytes() as f64 / 1_048_576.0);
    println!("  Total files : {}", node.file_count());
}

fn find_large_files(node: &dyn FsNode, threshold: u64) -> Vec<String> {
    node.find(&|n| !n.is_directory() && n.size_bytes() > threshold)
}

fn find_by_extension(node: &dyn FsNode, ext: &str) -> Vec<String> {
    let ext_owned = ext.to_string();
    node.find(&move |n| {
        !n.is_directory() && n.name().ends_with(&format!(".{}", ext_owned))
    })
}

fn main() {
    println!("=== Composite Pattern: File System ===\n");

    // Build a realistic project directory structure
    let mut src = Directory::new("src");
    src.add(Box::new(File::new("main.rs", 4_200)));
    src.add(Box::new(File::new("lib.rs", 12_800)));
    src.add(Box::new(File::new("config.rs", 3_100)));

    let mut handlers = Directory::new("handlers");
    handlers.add(Box::new(File::new("auth.rs", 8_500)));
    handlers.add(Box::new(File::new("users.rs", 6_200)));
    handlers.add(Box::new(File::new("payments.rs", 11_000)));

    let mut models = Directory::new("models");
    models.add(Box::new(File::new("user.rs", 4_800)));
    models.add(Box::new(File::new("order.rs", 7_300)));
    models.add(Box::new(File::new("product.rs", 5_100)));

    src.add(Box::new(handlers));
    src.add(Box::new(models));

    let mut assets = Directory::new("assets");
    assets.add(Box::new(File::new("logo.png", 145_000)));
    assets.add(Box::new(File::new("banner.jpg", 987_000)));
    assets.add(Box::new(File::new("style.css", 28_000)));

    let mut tests = Directory::new("tests");
    tests.add(Box::new(File::new("auth_test.rs", 5_600)));
    tests.add(Box::new(File::new("payment_test.rs", 8_900)));
    tests.add(Box::new(File::new("integration.rs", 22_000)));

    let mut docs = Directory::new("docs");
    docs.add(Box::new(File::new("README.md", 15_000)));
    docs.add(Box::new(File::new("API.md", 32_000)));
    docs.add(Box::new(File::new("CHANGELOG.md", 8_200)));

    let mut scripts = Directory::new("scripts");
    scripts.add(Box::new(File::new("deploy.sh", 3_200).executable()));
    scripts.add(Box::new(File::new("migrate.sh", 1_800).executable()));

    let mut root = Directory::new("my-project");
    root.add(Box::new(src));
    root.add(Box::new(assets));
    root.add(Box::new(tests));
    root.add(Box::new(docs));
    root.add(Box::new(scripts));
    root.add(Box::new(File::new("Cargo.toml", 1_200)));
    root.add(Box::new(File::new("Cargo.lock", 48_000)));
    root.add(Box::new(File::new(".gitignore", 600)));

    // ── Tree view ─────────────────────────────────────────────────────────────
    println!("=== Directory Tree ===");
    print_tree(&root);

    // ── Size statistics ───────────────────────────────────────────────────────
    size_report(&root);

    // ── Searches — work uniformly on directories and files ───────────────────
    println!("\n--- Files larger than 50 KB ---");
    let large = find_large_files(&root, 50_000);
    for f in &large { println!("  {}", f); }

    println!("\n--- Rust source files (.rs) ---");
    let rs_files = find_by_extension(&root, "rs");
    for f in &rs_files { println!("  {}", f); }

    println!("\n--- Markdown documentation ---");
    let md_files = find_by_extension(&root, "md");
    for f in &md_files { println!("  {}", f); }

    // Show that single-file operations match directory sums
    println!("\n--- Extension size breakdown ---");
    let mut ext_sizes: std::collections::HashMap<&str, u64> = std::collections::HashMap::new();
    root.depth_first(&mut |n, _| {
        if !n.is_directory() {
            let ext = n.name().rsplit('.').next().unwrap_or("none");
            *ext_sizes.entry(ext).or_insert(0) += n.size_bytes();
        }
    }, 0);
    let mut ext_list: Vec<_> = ext_sizes.iter().collect();
    ext_list.sort_by_key(|(_, s)| std::cmp::Reverse(**s));
    for (ext, size) in ext_list {
        println!("  .{:<8}: {:>10} bytes", ext, size);
    }
}
