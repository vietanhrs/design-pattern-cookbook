// Prototype Pattern — Document Template System
//
// Problem: A CMS needs pre-configured document templates (invoice, report,
// contract). Creating each from scratch is expensive; it's cheaper to clone
// an existing, fully-configured template and customize the clone.
//
// Rust angle: The Clone trait IS the Prototype interface. Rust's derive(Clone)
// performs a deep clone for most types. For types with heap-allocated or
// shared data, we implement Clone manually to get the correct semantics.
// Box<dyn PrototypeTemplate> requires a custom clone mechanism since
// trait objects aren't automatically Clone.

use std::collections::HashMap;
use std::fmt;

// ── Document metadata & content ──────────────────────────────────────────────

#[derive(Debug, Clone)]
pub struct PageMargins {
    pub top: f32,
    pub bottom: f32,
    pub left: f32,
    pub right: f32,
}

#[derive(Debug, Clone)]
pub struct FontStyle {
    pub family: String,
    pub size: u32,
    pub bold: bool,
    pub italic: bool,
}

#[derive(Debug, Clone)]
pub struct Section {
    pub title: String,
    pub content: String,
    pub is_required: bool,
}

#[derive(Debug, Clone)]
pub struct DocumentConfig {
    pub paper_size: String,
    pub margins: PageMargins,
    pub heading_font: FontStyle,
    pub body_font: FontStyle,
    pub show_page_numbers: bool,
    pub header_text: String,
    pub footer_text: String,
}

// ── Prototype trait ──────────────────────────────────────────────────────────
// Because trait objects (dyn Trait) are not Sized, Rust cannot automatically
// derive Clone for them. We add a clone_box() method that each concrete type
// implements, returning a new Box<dyn PrototypeTemplate>. This is the
// standard Rust workaround for "cloning a trait object".

pub trait PrototypeTemplate: fmt::Display {
    fn clone_box(&self) -> Box<dyn PrototypeTemplate>;
    fn name(&self) -> &str;
    fn set_title(&mut self, title: &str);
    fn set_variable(&mut self, key: &str, value: &str);
    fn add_section(&mut self, section: Section);
    fn render(&self) -> String;
}

// ── Concrete Prototype: Invoice Template ─────────────────────────────────────

#[derive(Debug, Clone)]
pub struct InvoiceTemplate {
    title: String,
    config: DocumentConfig,
    variables: HashMap<String, String>,  // e.g., {{client_name}}, {{due_date}}
    line_items: Vec<(String, f64, u32)>, // (description, unit_price, qty)
    sections: Vec<Section>,
    tax_rate: f64,
}

impl InvoiceTemplate {
    pub fn new() -> Self {
        let mut variables = HashMap::new();
        variables.insert("client_name".into(), "Acme Corp".into());
        variables.insert("invoice_number".into(), "INV-0001".into());
        variables.insert("due_date".into(), "2024-12-31".into());
        variables.insert("currency".into(), "USD".into());

        InvoiceTemplate {
            title: "Invoice".to_string(),
            config: DocumentConfig {
                paper_size: "A4".into(),
                margins: PageMargins { top: 2.5, bottom: 2.5, left: 2.0, right: 2.0 },
                heading_font: FontStyle { family: "Helvetica Neue".into(), size: 14, bold: true, italic: false },
                body_font: FontStyle { family: "Helvetica".into(), size: 10, bold: false, italic: false },
                show_page_numbers: true,
                header_text: "INVOICE".into(),
                footer_text: "Payment due within 30 days. Thank you for your business.".into(),
            },
            variables,
            line_items: vec![
                ("Professional Services".into(), 150.0, 8),
                ("Software License".into(), 99.0, 1),
            ],
            sections: vec![
                Section { title: "Payment Terms".into(), content: "Net 30".into(), is_required: true },
                Section { title: "Notes".into(), content: "".into(), is_required: false },
            ],
            tax_rate: 0.08,
        }
    }

    pub fn add_line_item(&mut self, description: &str, unit_price: f64, qty: u32) {
        self.line_items.push((description.to_string(), unit_price, qty));
    }

    fn subtotal(&self) -> f64 {
        self.line_items.iter().map(|(_, price, qty)| price * *qty as f64).sum()
    }
}

impl PrototypeTemplate for InvoiceTemplate {
    // Deep clone via the derived Clone trait, wrapped in a Box
    fn clone_box(&self) -> Box<dyn PrototypeTemplate> {
        Box::new(self.clone())
    }
    fn name(&self) -> &str { "Invoice" }
    fn set_title(&mut self, title: &str) { self.title = title.to_string(); }
    fn set_variable(&mut self, key: &str, value: &str) {
        self.variables.insert(key.to_string(), value.to_string());
    }
    fn add_section(&mut self, section: Section) { self.sections.push(section); }

    fn render(&self) -> String {
        let subtotal = self.subtotal();
        let tax = subtotal * self.tax_rate;
        let total = subtotal + tax;
        let client = self.variables.get("client_name").map(String::as_str).unwrap_or("N/A");
        let inv_no = self.variables.get("invoice_number").map(String::as_str).unwrap_or("N/A");
        let due    = self.variables.get("due_date").map(String::as_str).unwrap_or("N/A");

        let items: String = self.line_items.iter()
            .map(|(desc, price, qty)| {
                format!("  {:<30} {:>4} x ${:<8.2} = ${:.2}", desc, qty, price, price * *qty as f64)
            })
            .collect::<Vec<_>>().join("\n");

        format!(
            "╔══════════════════════════════════════╗\n\
             ║  {}  ║\n\
             ╠══════════════════════════════════════╣\n\
             ║ To: {:<33}║\n\
             ║ #:  {:<33}║\n\
             ║ Due:{:<33}║\n\
             ╠══════════════════════════════════════╣\n\
             {}\n\
             ╠══════════════════════════════════════╣\n\
             ║ Subtotal: ${:<26.2}║\n\
             ║ Tax ({:.0}%): ${:<24.2}║\n\
             ║ TOTAL:    ${:<26.2}║\n\
             ╚══════════════════════════════════════╝",
            self.title, client, inv_no, due, items,
            subtotal, self.tax_rate * 100.0, tax, total
        )
    }
}

impl fmt::Display for InvoiceTemplate {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}", self.render())
    }
}

// ── Concrete Prototype: Report Template ──────────────────────────────────────

#[derive(Debug, Clone)]
pub struct ReportTemplate {
    title: String,
    config: DocumentConfig,
    variables: HashMap<String, String>,
    sections: Vec<Section>,
    chart_placeholders: Vec<String>,
}

impl ReportTemplate {
    pub fn new() -> Self {
        let mut variables = HashMap::new();
        variables.insert("author".into(), "Analytics Team".into());
        variables.insert("period".into(), "Q4 2024".into());
        variables.insert("company".into(), "TechCorp".into());

        ReportTemplate {
            title: "Quarterly Business Report".to_string(),
            config: DocumentConfig {
                paper_size: "Letter".into(),
                margins: PageMargins { top: 3.0, bottom: 3.0, left: 2.5, right: 2.5 },
                heading_font: FontStyle { family: "Georgia".into(), size: 16, bold: true, italic: false },
                body_font: FontStyle { family: "Georgia".into(), size: 11, bold: false, italic: false },
                show_page_numbers: true,
                header_text: "CONFIDENTIAL — Business Report".into(),
                footer_text: "TechCorp Internal Report".into(),
            },
            variables,
            sections: vec![
                Section { title: "Executive Summary".into(), content: "[Summary goes here]".into(), is_required: true },
                Section { title: "Key Metrics".into(), content: "[Metrics table]".into(), is_required: true },
                Section { title: "Recommendations".into(), content: "[Recommendations]".into(), is_required: false },
            ],
            chart_placeholders: vec!["revenue_chart".into(), "user_growth_chart".into()],
        }
    }
}

impl PrototypeTemplate for ReportTemplate {
    fn clone_box(&self) -> Box<dyn PrototypeTemplate> { Box::new(self.clone()) }
    fn name(&self) -> &str { "Report" }
    fn set_title(&mut self, title: &str) { self.title = title.to_string(); }
    fn set_variable(&mut self, key: &str, value: &str) {
        self.variables.insert(key.to_string(), value.to_string());
    }
    fn add_section(&mut self, section: Section) { self.sections.push(section); }

    fn render(&self) -> String {
        let author  = self.variables.get("author").map(String::as_str).unwrap_or("N/A");
        let period  = self.variables.get("period").map(String::as_str).unwrap_or("N/A");
        let company = self.variables.get("company").map(String::as_str).unwrap_or("N/A");

        let sections: String = self.sections.iter()
            .map(|s| format!("  [§] {}: {}", s.title, s.content))
            .collect::<Vec<_>>().join("\n");

        format!(
            "=== {} ===\n\
             Company: {} | Period: {} | Author: {}\n\
             Charts: {}\n\
             ---\n{}\n---",
            self.title, company, period, author,
            self.chart_placeholders.join(", "),
            sections
        )
    }
}

impl fmt::Display for ReportTemplate {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result { write!(f, "{}", self.render()) }
}

// ── Template Registry (Prototype manager) ────────────────────────────────────
// Stores named prototype templates. Users request a clone to get their own copy.

pub struct TemplateRegistry {
    templates: HashMap<String, Box<dyn PrototypeTemplate>>,
}

impl TemplateRegistry {
    pub fn new() -> Self {
        TemplateRegistry { templates: HashMap::new() }
    }

    pub fn register(&mut self, name: &str, template: Box<dyn PrototypeTemplate>) {
        self.templates.insert(name.to_string(), template);
    }

    /// Returns a deep clone of the named template so each caller gets their own copy.
    pub fn get_clone(&self, name: &str) -> Option<Box<dyn PrototypeTemplate>> {
        self.templates.get(name).map(|t| t.clone_box())
    }
}

fn main() {
    println!("=== Prototype Pattern: Document Template System ===\n");

    // Build the registry with base prototypes
    let mut registry = TemplateRegistry::new();
    registry.register("invoice", Box::new(InvoiceTemplate::new()));
    registry.register("report",  Box::new(ReportTemplate::new()));

    // ── Clone and customize Invoice for Client A ──
    let mut inv_a = registry.get_clone("invoice").expect("invoice template exists");
    inv_a.set_title("Invoice – Client A");
    inv_a.set_variable("client_name", "Globex Corporation");
    inv_a.set_variable("invoice_number", "INV-2024-001");
    inv_a.set_variable("due_date", "2024-11-15");

    println!("{}\n", inv_a);

    // ── Clone and customize Invoice for Client B (same base, different data) ──
    let mut inv_b = registry.get_clone("invoice").expect("invoice template exists");
    inv_b.set_title("Invoice – Client B");
    inv_b.set_variable("client_name", "Initech Ltd.");
    inv_b.set_variable("invoice_number", "INV-2024-002");
    // Adding a custom section to B's clone only (A's clone is unaffected)
    inv_b.add_section(Section {
        title: "Rush Fee".into(),
        content: "24-hour turnaround surcharge applied".into(),
        is_required: true,
    });

    println!("{}\n", inv_b);

    // ── Clone and customize Report ──
    let mut rpt = registry.get_clone("report").expect("report template exists");
    rpt.set_title("Annual Security Audit Report");
    rpt.set_variable("author", "InfoSec Team");
    rpt.set_variable("period", "FY2024");
    rpt.set_variable("company", "SecureBank Inc.");
    rpt.add_section(Section {
        title: "Vulnerability Summary".into(),
        content: "3 critical, 12 medium, 45 low findings".into(),
        is_required: true,
    });

    println!("{}", rpt);
}
