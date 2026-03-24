/// # Visitor Pattern
///
/// Lets you define a new operation without changing the classes of the
/// elements on which it operates. Separates algorithms from object structure.
///
/// ## Real-World Scenario: Document Export System
/// A document tree (headings, paragraphs, images, code blocks) can be
/// exported to different formats (HTML, Markdown, plain text) by using
/// different visitors. Adding a new export format doesn't require changing
/// any document node.

use std::fmt;

// ─── Visitor Trait ───────────────────────────────────────────────────────────

/// Each visitor must handle every type of document node.
/// Adding a new node type requires updating this trait (the trade-off).
trait DocumentVisitor {
    fn visit_heading(&mut self, heading: &Heading);
    fn visit_paragraph(&mut self, paragraph: &Paragraph);
    fn visit_image(&mut self, image: &Image);
    fn visit_code_block(&mut self, code: &CodeBlock);

    fn result(&self) -> String;
}

// ─── Element Trait ───────────────────────────────────────────────────────────

/// Elements must accept a visitor. In Rust, we use enum dispatch or trait
/// objects. Here we use the trait approach for classic GoF fidelity.
trait DocumentNode: fmt::Debug {
    fn accept(&self, visitor: &mut dyn DocumentVisitor);
}

// ─── Concrete Elements ───────────────────────────────────────────────────────

#[derive(Debug)]
struct Heading {
    level: u8,
    text: String,
}

#[derive(Debug)]
struct Paragraph {
    text: String,
    bold: bool,
}

#[derive(Debug)]
struct Image {
    url: String,
    alt: String,
}

#[derive(Debug)]
struct CodeBlock {
    language: String,
    code: String,
}

impl DocumentNode for Heading {
    fn accept(&self, visitor: &mut dyn DocumentVisitor) {
        visitor.visit_heading(self);
    }
}

impl DocumentNode for Paragraph {
    fn accept(&self, visitor: &mut dyn DocumentVisitor) {
        visitor.visit_paragraph(self);
    }
}

impl DocumentNode for Image {
    fn accept(&self, visitor: &mut dyn DocumentVisitor) {
        visitor.visit_image(self);
    }
}

impl DocumentNode for CodeBlock {
    fn accept(&self, visitor: &mut dyn DocumentVisitor) {
        visitor.visit_code_block(self);
    }
}

// ─── Concrete Visitors ───────────────────────────────────────────────────────

/// Exports document to HTML
struct HtmlExporter {
    output: String,
}

impl HtmlExporter {
    fn new() -> Self {
        HtmlExporter {
            output: String::new(),
        }
    }
}

impl DocumentVisitor for HtmlExporter {
    fn visit_heading(&mut self, h: &Heading) {
        self.output
            .push_str(&format!("<h{}>{}</h{}>\n", h.level, h.text, h.level));
    }

    fn visit_paragraph(&mut self, p: &Paragraph) {
        if p.bold {
            self.output
                .push_str(&format!("<p><strong>{}</strong></p>\n", p.text));
        } else {
            self.output.push_str(&format!("<p>{}</p>\n", p.text));
        }
    }

    fn visit_image(&mut self, img: &Image) {
        self.output
            .push_str(&format!("<img src=\"{}\" alt=\"{}\" />\n", img.url, img.alt));
    }

    fn visit_code_block(&mut self, code: &CodeBlock) {
        self.output.push_str(&format!(
            "<pre><code class=\"language-{}\">{}</code></pre>\n",
            code.language, code.code
        ));
    }

    fn result(&self) -> String {
        self.output.clone()
    }
}

/// Exports document to Markdown
struct MarkdownExporter {
    output: String,
}

impl MarkdownExporter {
    fn new() -> Self {
        MarkdownExporter {
            output: String::new(),
        }
    }
}

impl DocumentVisitor for MarkdownExporter {
    fn visit_heading(&mut self, h: &Heading) {
        let hashes = "#".repeat(h.level as usize);
        self.output.push_str(&format!("{} {}\n\n", hashes, h.text));
    }

    fn visit_paragraph(&mut self, p: &Paragraph) {
        if p.bold {
            self.output.push_str(&format!("**{}**\n\n", p.text));
        } else {
            self.output.push_str(&format!("{}\n\n", p.text));
        }
    }

    fn visit_image(&mut self, img: &Image) {
        self.output
            .push_str(&format!("![{}]({})\n\n", img.alt, img.url));
    }

    fn visit_code_block(&mut self, code: &CodeBlock) {
        self.output
            .push_str(&format!("```{}\n{}\n```\n\n", code.language, code.code));
    }

    fn result(&self) -> String {
        self.output.clone()
    }
}

/// Collects statistics about the document (a non-export visitor)
struct StatsCollector {
    heading_count: usize,
    paragraph_count: usize,
    image_count: usize,
    code_block_count: usize,
    total_words: usize,
}

impl StatsCollector {
    fn new() -> Self {
        StatsCollector {
            heading_count: 0,
            paragraph_count: 0,
            image_count: 0,
            code_block_count: 0,
            total_words: 0,
        }
    }

    fn count_words(text: &str) -> usize {
        text.split_whitespace().count()
    }
}

impl DocumentVisitor for StatsCollector {
    fn visit_heading(&mut self, h: &Heading) {
        self.heading_count += 1;
        self.total_words += Self::count_words(&h.text);
    }

    fn visit_paragraph(&mut self, p: &Paragraph) {
        self.paragraph_count += 1;
        self.total_words += Self::count_words(&p.text);
    }

    fn visit_image(&mut self, _img: &Image) {
        self.image_count += 1;
    }

    fn visit_code_block(&mut self, code: &CodeBlock) {
        self.code_block_count += 1;
        self.total_words += Self::count_words(&code.code);
    }

    fn result(&self) -> String {
        format!(
            "Document Stats:\n  Headings: {}\n  Paragraphs: {}\n  Images: {}\n  Code blocks: {}\n  Total words: {}",
            self.heading_count, self.paragraph_count, self.image_count,
            self.code_block_count, self.total_words
        )
    }
}

// ─── Document (Object Structure) ─────────────────────────────────────────────

struct Document {
    nodes: Vec<Box<dyn DocumentNode>>,
}

impl Document {
    fn new() -> Self {
        Document { nodes: Vec::new() }
    }

    fn add(&mut self, node: Box<dyn DocumentNode>) {
        self.nodes.push(node);
    }

    /// Accept a visitor on all nodes — this is the key method
    fn accept(&self, visitor: &mut dyn DocumentVisitor) {
        for node in &self.nodes {
            node.accept(visitor);
        }
    }
}

// ─── Demo ────────────────────────────────────────────────────────────────────

fn main() {
    println!("=== Visitor Pattern: Document Export System ===\n");

    // Build a document
    let mut doc = Document::new();
    doc.add(Box::new(Heading {
        level: 1,
        text: "Design Patterns in Rust".to_string(),
    }));
    doc.add(Box::new(Paragraph {
        text: "Rust's ownership model makes some patterns unnecessary while others require creative adaptations.".to_string(),
        bold: false,
    }));
    doc.add(Box::new(Heading {
        level: 2,
        text: "The Visitor Pattern".to_string(),
    }));
    doc.add(Box::new(Paragraph {
        text: "Visitor separates algorithms from object structure.".to_string(),
        bold: true,
    }));
    doc.add(Box::new(CodeBlock {
        language: "rust".to_string(),
        code: "fn accept(&self, v: &mut dyn Visitor) {\n    v.visit(self);\n}".to_string(),
    }));
    doc.add(Box::new(Image {
        url: "https://example.com/visitor.png".to_string(),
        alt: "Visitor pattern diagram".to_string(),
    }));

    // Export to HTML
    let mut html = HtmlExporter::new();
    doc.accept(&mut html);
    println!("─── HTML Export ───");
    println!("{}", html.result());

    // Export to Markdown
    let mut md = MarkdownExporter::new();
    doc.accept(&mut md);
    println!("─── Markdown Export ───");
    println!("{}", md.result());

    // Collect statistics (new operation, no changes to nodes!)
    let mut stats = StatsCollector::new();
    doc.accept(&mut stats);
    println!("─── Statistics ───");
    println!("{}", stats.result());
}
