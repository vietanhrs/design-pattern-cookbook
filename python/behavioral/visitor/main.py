"""
Visitor Pattern — Document Model with Multiple Export Formats
=============================================================
Intent: Represent an operation to be performed on elements of an object
structure. Visitor lets you define a new operation without changing the classes
of the elements on which it operates.

Real-world scenario: A rich document model (headings, paragraphs, tables,
code blocks, images) that can be exported to multiple formats: HTML, Markdown,
and a plain-text summary — without modifying the document node classes.
A second example shows a tax calculator visitor over an expense object tree.

Pythonic notes:
- Python lacks function overloading, so visitor dispatch uses:
  1. functools.singledispatch for type-based multiple dispatch (idiomatic)
  2. Classic double-dispatch via accept()/visit_*() for strict pattern
  3. match/case on type (Python 3.10+) for inline dispatch
- __class_getitem__ / generic visitors not needed — singledispatch handles it
- ABC for node types gives a clear object structure contract
- The visitor's benefits are most visible when the node hierarchy is stable
  but new operations are added frequently (open/closed principle)
"""
from __future__ import annotations

import abc
import functools
import textwrap
from dataclasses import dataclass, field
from typing import Any


# ===========================================================================
# Part 1: Document Model
# ===========================================================================

# ---------------------------------------------------------------------------
# Document node hierarchy (the "elements")
# ---------------------------------------------------------------------------

class DocumentNode(abc.ABC):
    """Base class for all document nodes."""

    @abc.abstractmethod
    def accept(self, visitor: DocumentVisitor) -> Any:
        """Double-dispatch: ask the visitor to visit self."""
        ...


@dataclass
class Heading(DocumentNode):
    text: str
    level: int = 1   # 1=H1, 2=H2, 3=H3

    def accept(self, visitor: DocumentVisitor) -> Any:
        return visitor.visit_heading(self)


@dataclass
class Paragraph(DocumentNode):
    text: str
    bold: bool = False
    italic: bool = False

    def accept(self, visitor: DocumentVisitor) -> Any:
        return visitor.visit_paragraph(self)


@dataclass
class CodeBlock(DocumentNode):
    code: str
    language: str = "python"

    def accept(self, visitor: DocumentVisitor) -> Any:
        return visitor.visit_code_block(self)


@dataclass
class Image(DocumentNode):
    src: str
    alt_text: str
    width: int = 0   # 0 = not specified

    def accept(self, visitor: DocumentVisitor) -> Any:
        return visitor.visit_image(self)


@dataclass
class Table(DocumentNode):
    headers: list[str]
    rows: list[list[str]]

    def accept(self, visitor: DocumentVisitor) -> Any:
        return visitor.visit_table(self)


@dataclass
class HorizontalRule(DocumentNode):
    def accept(self, visitor: DocumentVisitor) -> Any:
        return visitor.visit_horizontal_rule(self)


@dataclass
class Document:
    title: str
    nodes: list[DocumentNode] = field(default_factory=list)

    def add(self, *nodes: DocumentNode) -> Document:
        self.nodes.extend(nodes)
        return self

    def accept(self, visitor: DocumentVisitor) -> str:
        parts = [visitor.visit_node(node) for node in self.nodes]
        return visitor.assemble(self.title, parts)


# ---------------------------------------------------------------------------
# Visitor interface
# ---------------------------------------------------------------------------

class DocumentVisitor(abc.ABC):
    """Abstract visitor for the document node hierarchy."""

    @abc.abstractmethod
    def visit_heading(self, node: Heading) -> str: ...

    @abc.abstractmethod
    def visit_paragraph(self, node: Paragraph) -> str: ...

    @abc.abstractmethod
    def visit_code_block(self, node: CodeBlock) -> str: ...

    @abc.abstractmethod
    def visit_image(self, node: Image) -> str: ...

    @abc.abstractmethod
    def visit_table(self, node: Table) -> str: ...

    def visit_horizontal_rule(self, node: HorizontalRule) -> str:
        return ""  # default: render nothing

    def visit_node(self, node: DocumentNode) -> str:
        return node.accept(self)

    def assemble(self, title: str, parts: list[str]) -> str:
        return "\n\n".join(p for p in parts if p)


# ---------------------------------------------------------------------------
# Concrete visitors (export formats)
# ---------------------------------------------------------------------------

class HTMLExporter(DocumentVisitor):
    """Renders the document as an HTML fragment."""

    def visit_heading(self, node: Heading) -> str:
        return f"<h{node.level}>{node.text}</h{node.level}>"

    def visit_paragraph(self, node: Paragraph) -> str:
        text = node.text
        if node.bold:   text = f"<strong>{text}</strong>"
        if node.italic: text = f"<em>{text}</em>"
        return f"<p>{text}</p>"

    def visit_code_block(self, node: CodeBlock) -> str:
        escaped = node.code.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        return f'<pre><code class="language-{node.language}">{escaped}</code></pre>'

    def visit_image(self, node: Image) -> str:
        width_attr = f' width="{node.width}"' if node.width else ""
        return f'<img src="{node.src}" alt="{node.alt_text}"{width_attr} />'

    def visit_table(self, node: Table) -> str:
        th = "".join(f"<th>{h}</th>" for h in node.headers)
        rows = "".join(
            "<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>"
            for row in node.rows
        )
        return f"<table><thead><tr>{th}</tr></thead><tbody>{rows}</tbody></table>"

    def visit_horizontal_rule(self, node: HorizontalRule) -> str:
        return "<hr />"

    def assemble(self, title: str, parts: list[str]) -> str:
        body = "\n".join(p for p in parts if p)
        return f"<!DOCTYPE html>\n<html>\n<head><title>{title}</title></head>\n<body>\n{body}\n</body>\n</html>"


class MarkdownExporter(DocumentVisitor):
    """Renders the document as GitHub-flavoured Markdown."""

    def visit_heading(self, node: Heading) -> str:
        return f"{'#' * node.level} {node.text}"

    def visit_paragraph(self, node: Paragraph) -> str:
        text = node.text
        if node.bold and node.italic: return f"***{text}***"
        if node.bold:   return f"**{text}**"
        if node.italic: return f"*{text}*"
        return text

    def visit_code_block(self, node: CodeBlock) -> str:
        return f"```{node.language}\n{node.code}\n```"

    def visit_image(self, node: Image) -> str:
        return f"![{node.alt_text}]({node.src})"

    def visit_table(self, node: Table) -> str:
        header_row = " | ".join(node.headers)
        separator  = " | ".join("---" for _ in node.headers)
        data_rows  = "\n".join(" | ".join(row) for row in node.rows)
        return f"{header_row}\n{separator}\n{data_rows}"

    def visit_horizontal_rule(self, node: HorizontalRule) -> str:
        return "---"


class PlainTextSummaryVisitor(DocumentVisitor):
    """Extracts only headings and paragraph text; strips all formatting."""

    def __init__(self, max_para_length: int = 80) -> None:
        self._max = max_para_length
        self._heading_count = 0
        self._word_count = 0

    def visit_heading(self, node: Heading) -> str:
        self._heading_count += 1
        return f"[H{node.level}] {node.text.upper()}"

    def visit_paragraph(self, node: Paragraph) -> str:
        words = node.text.split()
        self._word_count += len(words)
        return textwrap.fill(node.text, self._max)

    def visit_code_block(self, node: CodeBlock) -> str:
        return f"[CODE BLOCK: {node.language}, {len(node.code.splitlines())} lines]"

    def visit_image(self, node: Image) -> str:
        return f"[IMAGE: {node.alt_text}]"

    def visit_table(self, node: Table) -> str:
        return f"[TABLE: {len(node.headers)} columns, {len(node.rows)} rows]"

    def assemble(self, title: str, parts: list[str]) -> str:
        body = "\n\n".join(p for p in parts if p)
        return (
            f"DOCUMENT: {title.upper()}\n"
            f"{'=' * (len(title) + 10)}\n"
            f"{body}\n\n"
            f"[Stats: {self._heading_count} heading(s), {self._word_count} word(s)]"
        )


# ===========================================================================
# Part 2: singledispatch-based visitor (no accept() needed)
# ===========================================================================

@dataclass
class Salary:
    amount: float
    is_contractor: bool = False

@dataclass
class Bonus:
    amount: float

@dataclass
class Reimbursement:
    amount: float
    category: str  # "travel", "equipment", etc.

Expense = Salary | Bonus | Reimbursement


def make_tax_calculator(tax_rate: float = 0.25):
    """Returns a singledispatch visitor for tax calculation.

    No accept() method required — dispatch happens on the argument type.
    """

    @functools.singledispatch
    def calculate_tax(expense: object) -> float:
        raise TypeError(f"Unknown expense type: {type(expense)}")

    @calculate_tax.register
    def _(expense: Salary) -> float:
        rate = tax_rate * 1.15 if expense.is_contractor else tax_rate
        return expense.amount * rate

    @calculate_tax.register
    def _(expense: Bonus) -> float:
        return expense.amount * (tax_rate + 0.05)  # bonuses taxed at higher rate

    @calculate_tax.register
    def _(expense: Reimbursement) -> float:
        # Equipment reimbursements are non-taxable
        return 0.0 if expense.category == "equipment" else expense.amount * 0.10

    return calculate_tax


# ===========================================================================
# Demo
# ===========================================================================

if __name__ == "__main__":
    print("=== Visitor Pattern: Document Export & Tax Calculator ===\n")

    # Build a sample document
    doc = Document("Python Design Patterns")
    doc.add(
        Heading("Introduction", level=1),
        Paragraph(
            "Design patterns are reusable solutions to common software engineering problems. "
            "They were popularised by the Gang of Four book published in 1994."
        ),
        Heading("Visitor Pattern", level=2),
        Paragraph("The Visitor pattern separates algorithms from the objects on which they operate.", bold=True),
        CodeBlock(
            "def accept(self, visitor):\n    return visitor.visit(self)",
            language="python",
        ),
        HorizontalRule(),
        Heading("Pattern Comparison", level=2),
        Table(
            headers=["Pattern", "Relationship", "Best When"],
            rows=[
                ["Visitor",  "Inheritance",   "Stable structure, many operations"],
                ["Strategy", "Composition",   "Interchangeable algorithms"],
                ["Iterator", "Protocol",      "Sequential access to collection"],
            ],
        ),
        Image("architecture.png", "System Architecture Diagram", width=800),
        Paragraph("See the repository for full source code and examples.", italic=True),
    )

    # Export to HTML
    print("--- HTML Export (truncated) ---")
    html = doc.accept(HTMLExporter())
    print(html[:600] + "\n  ...")

    # Export to Markdown
    print("\n--- Markdown Export ---")
    md = doc.accept(MarkdownExporter())
    print(md)

    # Plain text summary
    print("\n--- Plain Text Summary ---")
    summary_visitor = PlainTextSummaryVisitor(max_para_length=70)
    summary = doc.accept(summary_visitor)
    print(summary)

    # singledispatch tax calculator
    print("\n--- Tax Calculator (singledispatch visitor) ---")
    expenses: list[Expense] = [
        Salary(10_000.0, is_contractor=False),
        Salary(8_000.0,  is_contractor=True),
        Bonus(2_000.0),
        Reimbursement(500.0, "travel"),
        Reimbursement(1_200.0, "equipment"),
    ]

    tax_calc = make_tax_calculator(tax_rate=0.25)
    total_tax = 0.0
    for exp in expenses:
        tax = tax_calc(exp)
        total_tax += tax
        print(f"  {type(exp).__name__:<18} amount=${getattr(exp, 'amount'):>8.2f}  tax=${tax:>7.2f}")
    print(f"  {'TOTAL':<18}                     tax=${total_tax:>7.2f}")

    # Add a new export format without modifying any node class
    print("\n--- New visitor: word counter (added without touching node classes) ---")

    class WordCountVisitor(DocumentVisitor):
        def __init__(self) -> None:
            self.counts: dict[str, int] = {}

        def visit_heading(self, node: Heading) -> str:
            self.counts["headings"] = self.counts.get("headings", 0) + 1
            return ""

        def visit_paragraph(self, node: Paragraph) -> str:
            words = len(node.text.split())
            self.counts["paragraph_words"] = self.counts.get("paragraph_words", 0) + words
            return ""

        def visit_code_block(self, node: CodeBlock) -> str:
            lines = len(node.code.splitlines())
            self.counts["code_lines"] = self.counts.get("code_lines", 0) + lines
            return ""

        def visit_image(self, node: Image) -> str:
            self.counts["images"] = self.counts.get("images", 0) + 1
            return ""

        def visit_table(self, node: Table) -> str:
            self.counts["table_rows"] = self.counts.get("table_rows", 0) + len(node.rows)
            return ""

    wc = WordCountVisitor()
    doc.accept(wc)
    print(f"  Document stats: {wc.counts}")
