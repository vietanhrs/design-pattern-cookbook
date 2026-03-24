// Command — Text Editor with Undo/Redo
//
// Problem: A collaborative text editor needs reversible edit operations.
// Each action (insert, delete, find-and-replace) must be undoable, redoable,
// and composable into macros that behave as a single undo step.
//
// Rust angle: Commands receive &mut Document as a parameter rather than
// capturing the document via Rc<RefCell<>>. This avoids reference cycles and
// runtime borrow overhead. The undo/redo stacks use Vec<Box<dyn Command>>
// for type-erased ownership. Macro commands demonstrate recursive composition.

use std::fmt;

// ── Document (Receiver) ────────────────────────────────────────────────────

#[derive(Debug, Clone)]
pub struct Document {
    content: String,
    cursor: usize,
}

impl Document {
    pub fn new() -> Self {
        Document { content: String::new(), cursor: 0 }
    }

    pub fn with_content(s: &str) -> Self {
        Document { content: s.to_string(), cursor: s.len() }
    }

    pub fn content(&self) -> &str { &self.content }
    pub fn cursor(&self) -> usize  { self.cursor }
}

impl fmt::Display for Document {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "\"{}\" (cursor @ {})", self.content, self.cursor)
    }
}

// ── Command Trait ──────────────────────────────────────────────────────────

pub trait Command: fmt::Debug {
    /// Apply the command to the document.
    fn execute(&mut self, doc: &mut Document);

    /// Reverse the effect of a previous execute call.
    fn undo(&mut self, doc: &mut Document);

    /// Human-readable name shown in undo history.
    fn description(&self) -> &str;
}

// ── InsertCommand ──────────────────────────────────────────────────────────

#[derive(Debug)]
pub struct InsertCommand {
    position: usize,
    text: String,
}

impl InsertCommand {
    pub fn new(position: usize, text: impl Into<String>) -> Box<Self> {
        Box::new(Self { position, text: text.into() })
    }

    /// Insert at the current cursor position.
    pub fn at_cursor(text: impl Into<String>, doc: &Document) -> Box<Self> {
        Box::new(Self { position: doc.cursor(), text: text.into() })
    }
}

impl Command for InsertCommand {
    fn execute(&mut self, doc: &mut Document) {
        let pos = self.position.min(doc.content.len());
        doc.content.insert_str(pos, &self.text);
        doc.cursor = pos + self.text.len();
    }

    fn undo(&mut self, doc: &mut Document) {
        let start = self.position.min(doc.content.len());
        let end = (start + self.text.len()).min(doc.content.len());
        doc.content.drain(start..end);
        doc.cursor = start;
    }

    fn description(&self) -> &str { "Insert text" }
}

// ── DeleteCommand ──────────────────────────────────────────────────────────

#[derive(Debug)]
pub struct DeleteCommand {
    position: usize,
    length: usize,
    saved: String, // populated on first execute; used for undo
}

impl DeleteCommand {
    pub fn new(position: usize, length: usize) -> Box<Self> {
        Box::new(Self { position, length, saved: String::new() })
    }
}

impl Command for DeleteCommand {
    fn execute(&mut self, doc: &mut Document) {
        let start = self.position.min(doc.content.len());
        let end   = (start + self.length).min(doc.content.len());
        self.saved = doc.content[start..end].to_string();
        doc.content.drain(start..end);
        doc.cursor = start;
    }

    fn undo(&mut self, doc: &mut Document) {
        let pos = self.position.min(doc.content.len());
        doc.content.insert_str(pos, &self.saved);
        doc.cursor = pos + self.saved.len();
    }

    fn description(&self) -> &str { "Delete text" }
}

// ── ReplaceAllCommand ──────────────────────────────────────────────────────

#[derive(Debug)]
pub struct ReplaceAllCommand {
    find: String,
    replace_with: String,
    original: String, // full snapshot for undo
    count: usize,
}

impl ReplaceAllCommand {
    pub fn new(find: impl Into<String>, replace_with: impl Into<String>) -> Box<Self> {
        Box::new(Self {
            find: find.into(),
            replace_with: replace_with.into(),
            original: String::new(),
            count: 0,
        })
    }
}

impl Command for ReplaceAllCommand {
    fn execute(&mut self, doc: &mut Document) {
        self.original = doc.content.clone();
        self.count    = doc.content.matches(self.find.as_str()).count();
        doc.content   = doc.content.replace(self.find.as_str(), &self.replace_with);
    }

    fn undo(&mut self, doc: &mut Document) {
        doc.content = self.original.clone();
    }

    fn description(&self) -> &str { "Find and replace" }
}

// ── MacroCommand (Composite) ───────────────────────────────────────────────
// Groups multiple commands into one undoable unit. Undo reverses in LIFO order.

#[derive(Debug)]
pub struct MacroCommand {
    name: String,
    commands: Vec<Box<dyn Command>>,
}

impl MacroCommand {
    pub fn new(name: impl Into<String>) -> Self {
        Self { name: name.into(), commands: Vec::new() }
    }

    pub fn add(mut self, cmd: Box<dyn Command>) -> Self {
        self.commands.push(cmd);
        self
    }
}

impl Command for MacroCommand {
    fn execute(&mut self, doc: &mut Document) {
        for cmd in &mut self.commands {
            cmd.execute(doc);
        }
    }

    fn undo(&mut self, doc: &mut Document) {
        for cmd in self.commands.iter_mut().rev() {
            cmd.undo(doc);
        }
    }

    fn description(&self) -> &str { &self.name }
}

// ── Editor (Invoker) ───────────────────────────────────────────────────────

pub struct Editor {
    document: Document,
    undo_stack: Vec<Box<dyn Command>>,
    redo_stack: Vec<Box<dyn Command>>,
}

impl Editor {
    pub fn new() -> Self {
        Self { document: Document::new(), undo_stack: Vec::new(), redo_stack: Vec::new() }
    }

    pub fn from_content(s: &str) -> Self {
        Self { document: Document::with_content(s), undo_stack: Vec::new(), redo_stack: Vec::new() }
    }

    /// Execute a command and push it onto the undo stack. Clears the redo stack.
    pub fn execute(&mut self, mut cmd: Box<dyn Command>) {
        println!("  EXEC  [{}]", cmd.description());
        cmd.execute(&mut self.document);
        self.undo_stack.push(cmd);
        self.redo_stack.clear();
        println!("  State: {}", self.document);
    }

    pub fn undo(&mut self) -> bool {
        if let Some(mut cmd) = self.undo_stack.pop() {
            println!("  UNDO  [{}]", cmd.description());
            cmd.undo(&mut self.document);
            self.redo_stack.push(cmd);
            println!("  State: {}", self.document);
            true
        } else {
            println!("  Nothing to undo.");
            false
        }
    }

    pub fn redo(&mut self) -> bool {
        if let Some(mut cmd) = self.redo_stack.pop() {
            println!("  REDO  [{}]", cmd.description());
            cmd.execute(&mut self.document);
            self.undo_stack.push(cmd);
            println!("  State: {}", self.document);
            true
        } else {
            println!("  Nothing to redo.");
            false
        }
    }

    pub fn content(&self) -> &str { self.document.content() }

    pub fn history_summary(&self) {
        println!("  Undo stack: {} item(s) | Redo stack: {} item(s)",
            self.undo_stack.len(), self.redo_stack.len());
    }
}

fn main() {
    println!("=== Command Pattern: Text Editor with Undo/Redo ===\n");

    let mut editor = Editor::new();

    println!("--- Building document via commands ---");
    editor.execute(InsertCommand::new(0, "Hello, World!"));
    editor.execute(InsertCommand::new(7, "Rust "));
    editor.execute(DeleteCommand::new(12, 6)); // remove "World"
    editor.execute(InsertCommand::new(12, "everyone"));
    editor.history_summary();

    println!("\n--- Undo twice ---");
    editor.undo();
    editor.undo();
    editor.history_summary();

    println!("\n--- Redo once ---");
    editor.redo();
    editor.history_summary();

    println!("\n--- Macro command: format document as one undo step ---");
    let format_macro = MacroCommand::new("Format document")
        .add(ReplaceAllCommand::new("Hello", "Hi"))
        .add(InsertCommand::new(0, "[EDITED] "))
        .add(ReplaceAllCommand::new("everyone", "all"));
    editor.execute(Box::new(format_macro));
    editor.history_summary();

    println!("\n--- Undo the entire macro in one step ---");
    editor.undo();
    editor.history_summary();

    println!("\n--- Working with pre-loaded content ---");
    let mut editor2 = Editor::from_content("The quick brown fox jumps over the lazy dog.");
    println!("  Initial: {}", editor2.content());
    editor2.execute(ReplaceAllCommand::new("fox", "Rust compiler"));
    editor2.execute(ReplaceAllCommand::new("dog", "GC language"));
    editor2.undo();
    editor2.undo();
    println!("  Fully undone: {}", editor2.content());
}
