"""
Prototype Pattern — Document Template System
============================================
Intent: Specify the kinds of objects to create using a prototypical instance,
and create new objects by copying (cloning) this prototype.

Real-world scenario: A document generation system where templates (invoices,
contracts, reports) are pre-configured prototypes. New documents are cloned
from templates and customized, avoiding expensive re-initialization.

Pythonic notes:
- copy.copy() for shallow clone, copy.deepcopy() for deep clone
- __copy__ and __deepcopy__ hooks for custom clone behavior
- Prototype registry as a class-level dict
- Python's copy module makes this pattern nearly free to implement
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, ClassVar


# ---------------------------------------------------------------------------
# Document components
# ---------------------------------------------------------------------------

@dataclass
class Address:
    street: str
    city: str
    country: str
    zip_code: str

    def __str__(self) -> str:
        return f"{self.street}, {self.city}, {self.zip_code}, {self.country}"


@dataclass
class LineItem:
    description: str
    quantity: int
    unit_price_cents: int

    @property
    def total_cents(self) -> int:
        return self.quantity * self.unit_price_cents

    def __str__(self) -> str:
        return (
            f"  {self.description:<35} {self.quantity:>3} x "
            f"${self.unit_price_cents/100:>8.2f} = "
            f"${self.total_cents/100:>9.2f}"
        )


@dataclass
class DocumentStyle:
    font_family: str = "Arial"
    primary_color: str = "#1a1a2e"
    logo_url: str = ""
    footer_text: str = ""
    show_watermark: bool = False
    watermark_text: str = "DRAFT"


# ---------------------------------------------------------------------------
# Prototype base and concrete documents
# ---------------------------------------------------------------------------

class Document:
    """Base prototype for all documents.

    Implements __copy__ and __deepcopy__ hooks to control cloning behavior:
    - Shallow copy: shares style (intentional, styles are read-only configs)
    - Deep copy: fully independent document including mutable line items
    """

    _registry: ClassVar[dict[str, Document]] = {}

    def __init__(
        self,
        doc_type: str,
        title: str,
        style: DocumentStyle | None = None,
    ) -> None:
        self.doc_type = doc_type
        self.title = title
        self.style = style or DocumentStyle()
        self.items: list[LineItem] = []
        self.metadata: dict[str, Any] = {}
        self._created_from_template: str | None = None

    def __copy__(self) -> Document:
        """Shallow clone — style is shared (flyweight-like), items list is new."""
        cls = type(self)
        clone = cls.__new__(cls)
        clone.__dict__.update(self.__dict__)
        # Make a new list but share the same LineItem refs (shallow)
        clone.items = list(self.items)
        clone.metadata = dict(self.metadata)
        return clone

    def __deepcopy__(self, memo: dict[int, Any]) -> Document:
        """Deep clone — everything is independent."""
        cls = type(self)
        clone = cls.__new__(cls)
        memo[id(self)] = clone
        for k, v in self.__dict__.items():
            setattr(clone, k, copy.deepcopy(v, memo))
        return clone

    def add_item(self, description: str, quantity: int, unit_price_cents: int) -> Document:
        self.items.append(LineItem(description, quantity, unit_price_cents))
        return self

    @property
    def subtotal_cents(self) -> int:
        return sum(item.total_cents for item in self.items)

    # --- Prototype registry ---

    @classmethod
    def register(cls, name: str, prototype: Document) -> None:
        cls._registry[name] = prototype

    @classmethod
    def clone_template(cls, name: str, deep: bool = True) -> Document:
        """Create a new document from a registered prototype."""
        if name not in cls._registry:
            raise KeyError(f"No template registered as '{name}'. Available: {list(cls._registry)}")
        template = cls._registry[name]
        clone = copy.deepcopy(template) if deep else copy.copy(template)
        clone._created_from_template = name
        return clone

    def render(self) -> str:
        lines = [
            f"{'=' * 60}",
            f"  {self.doc_type.upper()}: {self.title}",
            f"{'=' * 60}",
        ]
        if self._created_from_template:
            lines.append(f"  (Cloned from template: {self._created_from_template})")
        for k, v in self.metadata.items():
            lines.append(f"  {k}: {v}")
        if self.items:
            lines.append("\n  Line Items:")
            lines.append("  " + "-" * 55)
            for item in self.items:
                lines.append(str(item))
            lines.append("  " + "-" * 55)
            lines.append(f"  {'SUBTOTAL':>47}: ${self.subtotal_cents/100:>9.2f}")
        lines.append(f"{'=' * 60}")
        return "\n".join(lines)


class Invoice(Document):
    def __init__(self, title: str = "Invoice", style: DocumentStyle | None = None) -> None:
        super().__init__("Invoice", title, style)
        self.invoice_number: str = ""
        self.due_date: date = date.today() + timedelta(days=30)
        self.tax_rate: float = 0.0

    @property
    def tax_cents(self) -> int:
        return int(self.subtotal_cents * self.tax_rate)

    @property
    def total_cents(self) -> int:
        return self.subtotal_cents + self.tax_cents

    def render(self) -> str:
        base = super().render()
        tax_line = f"  {'TAX ({:.0%})'.format(self.tax_rate):>47}: ${self.tax_cents/100:>9.2f}"
        total_line = f"  {'TOTAL DUE':>47}: ${self.total_cents/100:>9.2f}"
        due_line = f"  Due: {self.due_date}"
        return base.rstrip("=" * 60) + f"\n{tax_line}\n{total_line}\n{due_line}\n{'=' * 60}"


class Contract(Document):
    def __init__(self, title: str = "Contract", style: DocumentStyle | None = None) -> None:
        super().__init__("Contract", title, style)
        self.clauses: list[str] = []
        self.parties: list[str] = []
        self.effective_date: date = date.today()

    def add_clause(self, clause: str) -> Contract:
        self.clauses.append(clause)
        return self

    def __deepcopy__(self, memo: dict[int, Any]) -> Contract:
        clone = super().__deepcopy__(memo)
        return clone  # type: ignore[return-value]

    def render(self) -> str:
        lines = [
            f"{'=' * 60}",
            f"  CONTRACT: {self.title}",
            f"  Effective: {self.effective_date}",
            f"  Parties: {', '.join(self.parties)}",
            f"{'=' * 60}",
        ]
        for i, clause in enumerate(self.clauses, 1):
            lines.append(f"  {i}. {clause}")
        lines.append("=" * 60)
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Setup templates and demonstrate cloning
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("=== Prototype Pattern: Document Template System ===\n")

    # --- Define prototype templates ---
    saas_invoice_template = Invoice(
        title="SaaS Subscription Invoice",
        style=DocumentStyle(
            font_family="Roboto",
            primary_color="#0066cc",
            footer_text="Thank you for your business!",
        ),
    )
    saas_invoice_template.tax_rate = 0.08  # 8% tax
    saas_invoice_template.add_item("Platform License (monthly)", 1, 49900)
    saas_invoice_template.add_item("Additional Seats (5)", 5, 1500)

    Document.register("saas_invoice", saas_invoice_template)

    nda_template = Contract(title="Non-Disclosure Agreement")
    nda_template.clauses = [
        "Both parties agree to keep all shared information strictly confidential.",
        "This agreement is effective for a period of 3 years from the effective date.",
        "Breach of this agreement may result in injunctive relief and damages.",
        "This agreement shall be governed by the laws of California.",
    ]
    Document.register("nda", nda_template)

    # --- Clone and customize invoices ---
    print("--- Cloning SaaS invoices from template ---\n")

    invoice_a = Document.clone_template("saas_invoice")
    assert isinstance(invoice_a, Invoice)
    invoice_a.title = "Invoice #INV-2024-001"
    invoice_a.invoice_number = "INV-2024-001"
    invoice_a.metadata = {"Customer": "Acme Corp", "Account": "acme-corp"}
    invoice_a.add_item("Premium Support Add-on", 1, 9900)  # Extra item for this customer
    print(invoice_a.render())

    invoice_b = Document.clone_template("saas_invoice")
    assert isinstance(invoice_b, Invoice)
    invoice_b.title = "Invoice #INV-2024-002"
    invoice_b.invoice_number = "INV-2024-002"
    invoice_b.metadata = {"Customer": "Globex Corp", "Account": "globex"}
    # invoice_b doesn't get the extra support item — deep clone isolation
    print(invoice_b.render())

    # Verify deep isolation: adding to invoice_a didn't affect invoice_b
    print(f"invoice_a items: {len(invoice_a.items)}, invoice_b items: {len(invoice_b.items)}")
    print(f"Deep clone isolation confirmed: {len(invoice_a.items) != len(invoice_b.items)}\n")

    # --- Clone NDA contracts ---
    print("--- Cloning NDA contracts from template ---\n")

    nda_a = Document.clone_template("nda")
    assert isinstance(nda_a, Contract)
    nda_a.parties = ["Acme Corp", "TechStart Inc"]
    nda_a.effective_date = date(2024, 3, 1)
    nda_a.clauses.append("Acme Corp retains all IP developed during this engagement.")
    print(nda_a.render())

    # Verify template not mutated
    template_nda = Document._registry["nda"]
    assert isinstance(template_nda, Contract)
    print(f"Template clauses still pristine: {len(template_nda.clauses)} clauses (no custom clause added)")
