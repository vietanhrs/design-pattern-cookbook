/**
 * Visitor Pattern — Invoice Processing Engine
 *
 * Problem: An invoicing system models different line-item types: ProductItem,
 * ServiceItem, SubscriptionItem, and DiscountItem. Multiple operations must
 * traverse all items: calculating totals, applying regional tax rules, rendering
 * to HTML/PDF, exporting to accounting software (CSV), and running compliance
 * audits. Adding each operation directly to item classes bloats them with
 * unrelated concerns and forces recompilation for every new report format.
 *
 * Solution: Define a Visitor interface with a visit method per item type.
 * Each item's accept() method calls visitor.visitXxx(this). New operations
 * are new visitor classes — item classes stay untouched. TypeScript's
 * overloaded visit signatures give type-safe access to each item's fields.
 */

// ── Line item types ───────────────────────────────────────────────────────────

interface Visitable {
  accept<R>(visitor: InvoiceVisitor<R>): R;
}

interface ProductItem extends Visitable {
  readonly kind: "product";
  readonly id: string;
  readonly name: string;
  readonly sku: string;
  readonly quantity: number;
  readonly unitPrice: number;
  readonly weightKg: number;
}

interface ServiceItem extends Visitable {
  readonly kind: "service";
  readonly id: string;
  readonly name: string;
  readonly hours: number;
  readonly hourlyRate: number;
  readonly technicianName: string;
}

interface SubscriptionItem extends Visitable {
  readonly kind: "subscription";
  readonly id: string;
  readonly planName: string;
  readonly seatsCount: number;
  readonly pricePerSeat: number;
  readonly billingCycle: "monthly" | "annual";
  readonly annualDiscountPct: number;
}

interface DiscountItem extends Visitable {
  readonly kind: "discount";
  readonly id: string;
  readonly description: string;
  readonly discountType: "fixed" | "percentage";
  readonly value: number;            // percentage (0-100) or fixed dollar amount
  readonly appliesTo: string[];      // item IDs this discount applies to
}

type LineItem = ProductItem | ServiceItem | SubscriptionItem | DiscountItem;

// ── Visitor interface ─────────────────────────────────────────────────────────

interface InvoiceVisitor<R> {
  visitProduct(item: ProductItem): R;
  visitService(item: ServiceItem): R;
  visitSubscription(item: SubscriptionItem): R;
  visitDiscount(item: DiscountItem): R;
}

// ── Concrete line-item factory helpers (implement accept) ─────────────────────

function createProduct(data: Omit<ProductItem, "kind" | "accept">): ProductItem {
  return {
    kind: "product",
    ...data,
    accept<R>(visitor: InvoiceVisitor<R>) { return visitor.visitProduct(this); },
  };
}

function createService(data: Omit<ServiceItem, "kind" | "accept">): ServiceItem {
  return {
    kind: "service",
    ...data,
    accept<R>(visitor: InvoiceVisitor<R>) { return visitor.visitService(this); },
  };
}

function createSubscription(data: Omit<SubscriptionItem, "kind" | "accept">): SubscriptionItem {
  return {
    kind: "subscription",
    ...data,
    accept<R>(visitor: InvoiceVisitor<R>) { return visitor.visitSubscription(this); },
  };
}

function createDiscount(data: Omit<DiscountItem, "kind" | "accept">): DiscountItem {
  return {
    kind: "discount",
    ...data,
    accept<R>(visitor: InvoiceVisitor<R>) { return visitor.visitDiscount(this); },
  };
}

// ── Invoice container ─────────────────────────────────────────────────────────

interface InvoiceMeta {
  invoiceNumber: string;
  issueDate: Date;
  dueDate: Date;
  customerName: string;
  customerCountry: string;
}

class Invoice {
  constructor(
    public readonly meta: InvoiceMeta,
    public readonly items: LineItem[]
  ) {}

  accept<R>(visitor: InvoiceVisitor<R>): R[] {
    return this.items.map((item) => item.accept(visitor));
  }
}

// ── Visitor 1: Total calculator ───────────────────────────────────────────────

class TotalCalculatorVisitor implements InvoiceVisitor<number> {
  visitProduct(item: ProductItem): number {
    return item.quantity * item.unitPrice;
  }

  visitService(item: ServiceItem): number {
    return item.hours * item.hourlyRate;
  }

  visitSubscription(item: SubscriptionItem): number {
    const base = item.seatsCount * item.pricePerSeat;
    if (item.billingCycle === "annual") {
      return base * 12 * (1 - item.annualDiscountPct / 100);
    }
    return base;
  }

  visitDiscount(item: DiscountItem): number {
    // Discounts return negative amounts; the invoice sums them
    return 0; // handled as adjustments in context
  }

  static calculate(invoice: Invoice): number {
    const visitor = new TotalCalculatorVisitor();
    const discounts = invoice.items.filter((i): i is DiscountItem => i.kind === "discount");
    const nonDiscounts = invoice.items.filter((i) => i.kind !== "discount");

    let subtotal = nonDiscounts.reduce((sum, item) => sum + item.accept(visitor), 0);

    // Apply discounts
    for (const d of discounts) {
      if (d.discountType === "percentage") {
        subtotal *= (1 - d.value / 100);
      } else {
        subtotal -= d.value;
      }
    }
    return Math.max(0, subtotal);
  }
}

// ── Visitor 2: Tax calculator (country-specific rules) ───────────────────────

interface TaxLine {
  itemId: string;
  itemName: string;
  baseAmount: number;
  taxRate: number;
  taxAmount: number;
  taxCategory: string;
}

class TaxCalculatorVisitor implements InvoiceVisitor<TaxLine> {
  // Tax rates vary by country and item type
  private readonly vatRates: Record<string, { product: number; service: number; digital: number }> = {
    US:  { product: 0.08,  service: 0.00,  digital: 0.00  },
    GB:  { product: 0.20,  service: 0.20,  digital: 0.20  },
    DE:  { product: 0.19,  service: 0.19,  digital: 0.19  },
    AU:  { product: 0.10,  service: 0.10,  digital: 0.10  },
  };

  constructor(private readonly country: string) {}

  private rates() {
    return this.vatRates[this.country] ?? { product: 0, service: 0, digital: 0 };
  }

  visitProduct(item: ProductItem): TaxLine {
    const base   = item.quantity * item.unitPrice;
    const rate   = this.rates().product;
    return { itemId: item.id, itemName: item.name, baseAmount: base, taxRate: rate, taxAmount: base * rate, taxCategory: "goods" };
  }

  visitService(item: ServiceItem): TaxLine {
    const base   = item.hours * item.hourlyRate;
    const rate   = this.rates().service;
    return { itemId: item.id, itemName: item.name, baseAmount: base, taxRate: rate, taxAmount: base * rate, taxCategory: "services" };
  }

  visitSubscription(item: SubscriptionItem): TaxLine {
    const base   = item.seatsCount * item.pricePerSeat * (item.billingCycle === "annual" ? 12 * (1 - item.annualDiscountPct / 100) : 1);
    const rate   = this.rates().digital;
    return { itemId: item.id, itemName: item.planName, baseAmount: base, taxRate: rate, taxAmount: base * rate, taxCategory: "digital-services" };
  }

  visitDiscount(_item: DiscountItem): TaxLine {
    return { itemId: _item.id, itemName: _item.description, baseAmount: 0, taxRate: 0, taxAmount: 0, taxCategory: "discount" };
  }

  static breakdown(invoice: Invoice): TaxLine[] {
    const visitor = new TaxCalculatorVisitor(invoice.meta.customerCountry);
    return invoice.accept(visitor);
  }
}

// ── Visitor 3: HTML renderer ──────────────────────────────────────────────────

class HtmlRendererVisitor implements InvoiceVisitor<string> {
  visitProduct(item: ProductItem): string {
    const total = (item.quantity * item.unitPrice).toFixed(2);
    return `<tr class="product-row">
  <td>${item.name} <small>(SKU: ${item.sku})</small></td>
  <td class="qty">${item.quantity} × $${item.unitPrice.toFixed(2)}</td>
  <td class="amount">$${total}</td>
</tr>`;
  }

  visitService(item: ServiceItem): string {
    const total = (item.hours * item.hourlyRate).toFixed(2);
    return `<tr class="service-row">
  <td>${item.name} <small>(by ${item.technicianName})</small></td>
  <td class="qty">${item.hours}h × $${item.hourlyRate.toFixed(2)}/h</td>
  <td class="amount">$${total}</td>
</tr>`;
  }

  visitSubscription(item: SubscriptionItem): string {
    const base  = item.seatsCount * item.pricePerSeat;
    const multi = item.billingCycle === "annual" ? 12 : 1;
    const total = (base * multi * (1 - item.annualDiscountPct / 100)).toFixed(2);
    const note  = item.billingCycle === "annual" ? ` (${item.annualDiscountPct}% annual discount)` : "";
    return `<tr class="subscription-row">
  <td>${item.planName} — ${item.seatsCount} seats${note}</td>
  <td class="qty">${item.billingCycle}</td>
  <td class="amount">$${total}</td>
</tr>`;
  }

  visitDiscount(item: DiscountItem): string {
    const display = item.discountType === "percentage" ? `-${item.value}%` : `-$${item.value.toFixed(2)}`;
    return `<tr class="discount-row">
  <td colspan="2"><em>${item.description}</em></td>
  <td class="amount discount">${display}</td>
</tr>`;
  }

  static render(invoice: Invoice): string {
    const visitor  = new HtmlRendererVisitor();
    const rows     = invoice.accept(visitor).join("\n");
    const subtotal = TotalCalculatorVisitor.calculate(invoice);
    const taxLines = TaxCalculatorVisitor.breakdown(invoice);
    const tax      = taxLines.reduce((s, t) => s + t.taxAmount, 0);

    return `<!DOCTYPE html>
<html>
<head><title>Invoice ${invoice.meta.invoiceNumber}</title></head>
<body>
<h1>Invoice ${invoice.meta.invoiceNumber}</h1>
<p>Customer: ${invoice.meta.customerName} (${invoice.meta.customerCountry})</p>
<p>Issued: ${invoice.meta.issueDate.toDateString()} | Due: ${invoice.meta.dueDate.toDateString()}</p>
<table>
<thead><tr><th>Description</th><th>Quantity/Rate</th><th>Amount</th></tr></thead>
<tbody>
${rows}
</tbody>
<tfoot>
  <tr><td colspan="2">Subtotal</td><td>$${subtotal.toFixed(2)}</td></tr>
  <tr><td colspan="2">Tax (${invoice.meta.customerCountry})</td><td>$${tax.toFixed(2)}</td></tr>
  <tr><td colspan="2"><strong>Total Due</strong></td><td><strong>$${(subtotal + tax).toFixed(2)}</strong></td></tr>
</tfoot>
</table>
</body>
</html>`;
  }
}

// ── Visitor 4: CSV exporter (for accounting software import) ──────────────────

interface CsvRow {
  date: string;
  invoiceNumber: string;
  customer: string;
  lineItemId: string;
  description: string;
  category: string;
  amount: number;
}

class CsvExportVisitor implements InvoiceVisitor<CsvRow> {
  constructor(private readonly invoice: Invoice) {}

  private base() {
    return {
      date: this.invoice.meta.issueDate.toISOString().slice(0, 10),
      invoiceNumber: this.invoice.meta.invoiceNumber,
      customer: this.invoice.meta.customerName,
    };
  }

  visitProduct(item: ProductItem): CsvRow {
    return { ...this.base(), lineItemId: item.id, description: item.name, category: "product", amount: item.quantity * item.unitPrice };
  }

  visitService(item: ServiceItem): CsvRow {
    return { ...this.base(), lineItemId: item.id, description: `${item.name} (${item.technicianName})`, category: "service", amount: item.hours * item.hourlyRate };
  }

  visitSubscription(item: SubscriptionItem): CsvRow {
    const amount = item.seatsCount * item.pricePerSeat * (item.billingCycle === "annual" ? 12 * (1 - item.annualDiscountPct / 100) : 1);
    return { ...this.base(), lineItemId: item.id, description: `${item.planName} (${item.seatsCount} seats)`, category: "subscription", amount };
  }

  visitDiscount(item: DiscountItem): CsvRow {
    return { ...this.base(), lineItemId: item.id, description: item.description, category: "discount", amount: item.discountType === "fixed" ? -item.value : 0 };
  }

  static export(invoice: Invoice): string {
    const visitor = new CsvExportVisitor(invoice);
    const rows    = invoice.accept(visitor);
    const header  = "date,invoice_number,customer,line_item_id,description,category,amount";
    const lines   = rows.map((r) => `${r.date},${r.invoiceNumber},${r.customer},${r.lineItemId},"${r.description}",${r.category},${r.amount.toFixed(2)}`);
    return [header, ...lines].join("\n");
  }
}

// ── Demo ─────────────────────────────────────────────────────────────────────

function main() {
  console.log("=== Invoice Processing Engine — Visitor Pattern ===\n");

  const invoice = new Invoice(
    {
      invoiceNumber: "INV-2024-0042",
      issueDate: new Date("2024-02-01"),
      dueDate:   new Date("2024-03-01"),
      customerName: "Acme Corp",
      customerCountry: "GB",
    },
    [
      createProduct({
        id: "li_001", name: "MacBook Pro 16\"", sku: "MBP-16-M3-PRO",
        quantity: 3, unitPrice: 2499.99, weightKg: 2.14,
      }),
      createProduct({
        id: "li_002", name: "Thunderbolt Dock", sku: "DOCK-TB4",
        quantity: 3, unitPrice: 249.99, weightKg: 0.5,
      }),
      createService({
        id: "li_003", name: "On-site macOS setup & MDM enrolment",
        hours: 8, hourlyRate: 150, technicianName: "Sarah Chen",
      }),
      createSubscription({
        id: "li_004", planName: "Fleet Management Pro",
        seatsCount: 3, pricePerSeat: 45, billingCycle: "annual",
        annualDiscountPct: 15,
      }),
      createDiscount({
        id: "li_005", description: "New customer discount (10%)",
        discountType: "percentage", value: 10,
        appliesTo: ["li_001", "li_002"],
      }),
    ]
  );

  // ── Visitor 1: Calculate total ───────────────────────────────────────────
  console.log("--- Totals ---");
  const subtotal = TotalCalculatorVisitor.calculate(invoice);
  console.log(`Subtotal (after discounts): $${subtotal.toFixed(2)}`);

  // ── Visitor 2: Tax breakdown ─────────────────────────────────────────────
  console.log("\n--- UK Tax Breakdown ---");
  const taxLines = TaxCalculatorVisitor.breakdown(invoice);
  let totalTax = 0;
  taxLines.forEach((t) => {
    if (t.taxAmount > 0) {
      console.log(`  ${t.itemName.padEnd(40)} base=$${t.baseAmount.toFixed(2).padStart(8)}  VAT ${(t.taxRate * 100).toFixed(0)}%  =  $${t.taxAmount.toFixed(2)}`);
      totalTax += t.taxAmount;
    }
  });
  console.log(`  Total VAT: $${totalTax.toFixed(2)}`);
  console.log(`  TOTAL DUE: $${(subtotal + totalTax).toFixed(2)}`);

  // ── Visitor 3: HTML rendering ────────────────────────────────────────────
  console.log("\n--- HTML Output (excerpt) ---");
  const html = HtmlRendererVisitor.render(invoice);
  // Print just the table body section
  const tableStart = html.indexOf("<tbody>");
  const tableEnd   = html.indexOf("</tfoot>") + 8;
  console.log(html.slice(tableStart, tableEnd));

  // ── Visitor 4: CSV export ─────────────────────────────────────────────────
  console.log("\n--- CSV Export ---");
  console.log(CsvExportVisitor.export(invoice));

  // ── Different country — same invoice, different tax rules ─────────────────
  console.log("\n--- US Version (no service tax, lower rates) ---");
  const usInvoice = new Invoice(
    { ...invoice.meta, customerCountry: "US", customerName: "Acme Corp USA" },
    invoice.items
  );
  const usTax = TaxCalculatorVisitor.breakdown(usInvoice).reduce((s, t) => s + t.taxAmount, 0);
  const usSubtotal = TotalCalculatorVisitor.calculate(usInvoice);
  console.log(`Subtotal: $${usSubtotal.toFixed(2)}  |  US Tax: $${usTax.toFixed(2)}  |  Total: $${(usSubtotal + usTax).toFixed(2)}`);
}

main();
