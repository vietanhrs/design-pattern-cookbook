/**
 * Prototype Pattern — Document Template System
 *
 * Problem: A document editor has complex template objects (invoice, contract,
 * report) pre-configured with styles, sections, and metadata. Creating these
 * from scratch each time is expensive and error-prone. We need to stamp out
 * new documents from templates efficiently.
 *
 * Solution: Implement a clone() method on each document type. New documents
 * are created by copying a prototype, then customizing the clone — avoiding
 * repeated initialization and preserving the template's default state.
 */

// ── Value objects (deeply cloneable) ─────────────────────────────────────────

interface TextStyle {
  fontFamily: string;
  fontSize: number;
  bold: boolean;
  italic: boolean;
  color: string;
}

interface PageLayout {
  width: number;    // mm
  height: number;   // mm
  marginTop: number;
  marginBottom: number;
  marginLeft: number;
  marginRight: number;
}

// ── Prototype interface ───────────────────────────────────────────────────────

interface Cloneable<T> {
  clone(): T;
}

// ── Document Section ──────────────────────────────────────────────────────────

class DocumentSection implements Cloneable<DocumentSection> {
  constructor(
    public title: string,
    public content: string,
    public style: TextStyle,
    public readonly sectionId: string = `sec_${Math.random().toString(36).slice(2, 7)}`
  ) {}

  clone(): DocumentSection {
    // Deep clone: create new objects for reference types
    return new DocumentSection(
      this.title,
      this.content,
      { ...this.style },   // shallow copy is safe — TextStyle is a flat object
      `sec_${Math.random().toString(36).slice(2, 7)}`
    );
  }

  toString(): string {
    return `[${this.title}] ${this.content.slice(0, 50)}...`;
  }
}

// ── Document (Prototype) ──────────────────────────────────────────────────────

class Document implements Cloneable<Document> {
  readonly createdAt: Date;
  private lastModified: Date;

  constructor(
    public title: string,
    public documentType: "invoice" | "contract" | "report" | "proposal",
    public layout: PageLayout,
    public sections: DocumentSection[],
    public metadata: Record<string, string>,
    public readonly documentId: string = `doc_${Math.random().toString(36).slice(2, 9)}`
  ) {
    this.createdAt = new Date();
    this.lastModified = new Date();
  }

  addSection(section: DocumentSection): this {
    this.sections.push(section);
    this.touch();
    return this;
  }

  updateMetadata(key: string, value: string): this {
    this.metadata[key] = value;
    this.touch();
    return this;
  }

  private touch(): void {
    this.lastModified = new Date();
  }

  getLastModified(): Date {
    return this.lastModified;
  }

  /**
   * Deep clone: all nested objects and arrays are copied so mutations
   * on the clone don't affect the prototype.
   */
  clone(): Document {
    return new Document(
      this.title,
      this.documentType,
      { ...this.layout },                          // shallow — PageLayout is flat
      this.sections.map((s) => s.clone()),         // deep clone each section
      { ...this.metadata },                        // shallow — values are strings
      // New documentId so the clone is a distinct document
      `doc_${Math.random().toString(36).slice(2, 9)}`
    );
  }

  toString(): string {
    return `Document(${this.documentId}) "${this.title}" [${this.documentType}] — ${this.sections.length} sections`;
  }
}

// ── Prototype Registry ────────────────────────────────────────────────────────

class DocumentTemplateRegistry {
  private templates = new Map<string, Document>();

  register(name: string, template: Document): void {
    this.templates.set(name, template);
    console.log(`[Registry] Registered template: "${name}"`);
  }

  create(templateName: string): Document {
    const template = this.templates.get(templateName);
    if (!template) {
      throw new Error(`No template registered under "${templateName}"`);
    }
    const doc = template.clone();
    console.log(`[Registry] Cloned template "${templateName}" → ${doc.documentId}`);
    return doc;
  }

  listTemplates(): string[] {
    return [...this.templates.keys()];
  }
}

// ── Demo ─────────────────────────────────────────────────────────────────────

function createInvoiceTemplate(): Document {
  const headerStyle: TextStyle = {
    fontFamily: "Helvetica",
    fontSize: 24,
    bold: true,
    italic: false,
    color: "#1a1a2e",
  };
  const bodyStyle: TextStyle = {
    fontFamily: "Helvetica",
    fontSize: 11,
    bold: false,
    italic: false,
    color: "#333333",
  };
  const layout: PageLayout = {
    width: 210, height: 297,
    marginTop: 20, marginBottom: 20, marginLeft: 25, marginRight: 25,
  };

  return new Document(
    "Invoice Template",
    "invoice",
    layout,
    [
      new DocumentSection("Header", "INVOICE\n{{company_name}}\n{{company_address}}", headerStyle),
      new DocumentSection("Bill To", "Bill To:\n{{client_name}}\n{{client_address}}", bodyStyle),
      new DocumentSection("Line Items", "| Item | Qty | Unit Price | Total |\n{{line_items}}", bodyStyle),
      new DocumentSection("Total", "Subtotal: {{subtotal}}\nTax ({{tax_rate}}%): {{tax}}\nTotal: {{total}}", bodyStyle),
      new DocumentSection("Payment Terms", "Payment due within 30 days.\nBank details: {{bank_details}}", bodyStyle),
    ],
    {
      currency: "USD",
      paymentTerms: "Net 30",
      templateVersion: "2.1",
    }
  );
}

function main() {
  const registry = new DocumentTemplateRegistry();

  // Register templates once
  registry.register("invoice-standard", createInvoiceTemplate());
  registry.register("invoice-eu", (() => {
    const doc = createInvoiceTemplate().clone();
    doc.updateMetadata("currency", "EUR");
    doc.updateMetadata("vatLabel", "VAT");
    return doc;
  })());

  console.log("\nAvailable templates:", registry.listTemplates());

  // --- Generate Invoice #1 ---
  const invoice1 = registry.create("invoice-standard");
  invoice1.title = "Invoice #INV-2024-001";
  invoice1.updateMetadata("invoiceNumber", "INV-2024-001");
  invoice1.updateMetadata("clientName", "Acme Corp");
  // Customize the first section without affecting the template
  invoice1.sections[0].content = "INVOICE\nMy Company LLC\n123 Business Ave, Portland, OR";

  // --- Generate Invoice #2 ---
  const invoice2 = registry.create("invoice-standard");
  invoice2.title = "Invoice #INV-2024-002";
  invoice2.updateMetadata("invoiceNumber", "INV-2024-002");
  invoice2.updateMetadata("clientName", "TechStart Inc");
  invoice2.sections[0].content = "INVOICE\nMy Company LLC\n123 Business Ave, Portland, OR";

  // Verify independence — changes to invoice1 don't bleed into invoice2
  console.log("\n=== Independence check ===");
  console.log("invoice1 client:", invoice1.metadata.clientName);  // Acme Corp
  console.log("invoice2 client:", invoice2.metadata.clientName);  // TechStart Inc
  console.log("Same sections array?", invoice1.sections === invoice2.sections);   // false
  console.log("Same section[0] ref?", invoice1.sections[0] === invoice2.sections[0]); // false

  // EU invoice — different default metadata
  const euInvoice = registry.create("invoice-eu");
  console.log("\n=== EU Invoice ===");
  console.log("Currency:", euInvoice.metadata.currency); // EUR
  console.log("VAT label:", euInvoice.metadata.vatLabel); // VAT

  console.log("\n=== Summary ===");
  console.log(invoice1.toString());
  console.log(invoice2.toString());
  console.log(euInvoice.toString());
}

main();
