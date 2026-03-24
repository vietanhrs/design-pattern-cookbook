"""
Bridge Pattern — Report Rendering Engine
=========================================
Intent: Decouple an abstraction from its implementation so that the two can
vary independently.

Real-world scenario: A reporting system where reports (Sales, Inventory, User)
can be rendered in different formats (PDF, HTML, CSV, Excel). Without Bridge,
you'd need N×M classes (SalesPDFReport, SalesHTMLReport, InventoryPDFReport…).
Bridge lets you combine any report type with any renderer independently.

Pythonic notes:
- Python's ABC + composition achieves Bridge naturally
- The "implementation" can be injected via __init__ (dependency injection)
- Protocol can serve as a lighter alternative to ABC for the implementor
"""
from __future__ import annotations

import abc
import csv
import io
from dataclasses import dataclass
from datetime import date
from typing import Any


# ---------------------------------------------------------------------------
# Implementor hierarchy (rendering backends)
# ---------------------------------------------------------------------------

class ReportRenderer(abc.ABC):
    """Implementor: defines the interface for rendering primitives."""

    @abc.abstractmethod
    def render_title(self, text: str) -> str: ...

    @abc.abstractmethod
    def render_subtitle(self, text: str) -> str: ...

    @abc.abstractmethod
    def render_table(self, headers: list[str], rows: list[list[Any]]) -> str: ...

    @abc.abstractmethod
    def render_summary(self, key_values: dict[str, Any]) -> str: ...

    @abc.abstractmethod
    def finalize(self, parts: list[str]) -> str:
        """Combine rendered parts into the final output."""
        ...


class HTMLRenderer(ReportRenderer):
    """Concrete implementor: renders to HTML."""

    def render_title(self, text: str) -> str:
        return f"<h1>{text}</h1>"

    def render_subtitle(self, text: str) -> str:
        return f"<h2>{text}</h2>"

    def render_table(self, headers: list[str], rows: list[list[Any]]) -> str:
        th = "".join(f"<th>{h}</th>" for h in headers)
        body = ""
        for row in rows:
            td = "".join(f"<td>{cell}</td>" for cell in row)
            body += f"<tr>{td}</tr>"
        return f"<table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>"

    def render_summary(self, key_values: dict[str, Any]) -> str:
        items = "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in key_values.items())
        return f"<dl>{items}</dl>"

    def finalize(self, parts: list[str]) -> str:
        body = "\n".join(parts)
        return f"<!DOCTYPE html><html><body>\n{body}\n</body></html>"


class PlainTextRenderer(ReportRenderer):
    """Concrete implementor: renders to plain text (terminal / email)."""

    def render_title(self, text: str) -> str:
        return f"\n{'=' * 60}\n  {text.upper()}\n{'=' * 60}"

    def render_subtitle(self, text: str) -> str:
        return f"\n{text}\n{'-' * 40}"

    def render_table(self, headers: list[str], rows: list[list[Any]]) -> str:
        widths = [max(len(str(h)), max((len(str(r[i])) for r in rows), default=0))
                  for i, h in enumerate(headers)]
        def fmt_row(row: list[Any]) -> str:
            return "  " + "  ".join(str(cell).ljust(w) for cell, w in zip(row, widths))
        sep = "  " + "  ".join("-" * w for w in widths)
        lines = [fmt_row(headers), sep] + [fmt_row(row) for row in rows]
        return "\n".join(lines)

    def render_summary(self, key_values: dict[str, Any]) -> str:
        lines = [f"  {k}: {v}" for k, v in key_values.items()]
        return "\n".join(lines)

    def finalize(self, parts: list[str]) -> str:
        return "\n".join(parts)


class CSVRenderer(ReportRenderer):
    """Concrete implementor: renders to CSV format."""

    def render_title(self, text: str) -> str:
        return f"# {text}"

    def render_subtitle(self, text: str) -> str:
        return f"# {text}"

    def render_table(self, headers: list[str], rows: list[list[Any]]) -> str:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(headers)
        writer.writerows(rows)
        return buf.getvalue().strip()

    def render_summary(self, key_values: dict[str, Any]) -> str:
        buf = io.StringIO()
        writer = csv.writer(buf)
        for k, v in key_values.items():
            writer.writerow([k, v])
        return buf.getvalue().strip()

    def finalize(self, parts: list[str]) -> str:
        return "\n".join(parts)


# ---------------------------------------------------------------------------
# Abstraction hierarchy (report types)
# ---------------------------------------------------------------------------

@dataclass
class ReportPeriod:
    start: date
    end: date

    def __str__(self) -> str:
        return f"{self.start} to {self.end}"


class Report(abc.ABC):
    """Abstraction: a business report.

    Holds a reference to the implementor (renderer).
    The renderer can be swapped at any time — even at runtime.
    """

    def __init__(self, renderer: ReportRenderer, period: ReportPeriod) -> None:
        self._renderer = renderer  # Bridge to implementor
        self._period = period

    @property
    def renderer(self) -> ReportRenderer:
        return self._renderer

    @renderer.setter
    def renderer(self, value: ReportRenderer) -> None:
        """Allow swapping the renderer at runtime."""
        self._renderer = value

    @abc.abstractmethod
    def _generate_parts(self) -> list[str]:
        """Subclasses build the report using renderer primitives."""
        ...

    def generate(self) -> str:
        """Template method — calls the implementor via self._renderer."""
        parts = self._generate_parts()
        return self._renderer.finalize(parts)


class SalesReport(Report):
    """Refined abstraction: Monthly sales report."""

    def __init__(
        self,
        renderer: ReportRenderer,
        period: ReportPeriod,
        sales_data: list[dict[str, Any]],
    ) -> None:
        super().__init__(renderer, period)
        self._sales_data = sales_data

    def _generate_parts(self) -> list[str]:
        r = self._renderer
        total_revenue = sum(row["revenue"] for row in self._sales_data)
        total_units = sum(row["units"] for row in self._sales_data)

        headers = ["Product", "Units Sold", "Revenue ($)", "Margin (%)"]
        rows = [
            [d["product"], d["units"], f"{d['revenue']:,.2f}", f"{d['margin']*100:.1f}"]
            for d in self._sales_data
        ]

        return [
            r.render_title(f"Sales Report — {self._period}"),
            r.render_subtitle("Sales by Product"),
            r.render_table(headers, rows),
            r.render_subtitle("Summary"),
            r.render_summary({
                "Period": str(self._period),
                "Total Revenue": f"${total_revenue:,.2f}",
                "Total Units": total_units,
                "Products": len(self._sales_data),
            }),
        ]


class InventoryReport(Report):
    """Refined abstraction: Inventory status report."""

    def __init__(
        self,
        renderer: ReportRenderer,
        period: ReportPeriod,
        inventory: list[dict[str, Any]],
    ) -> None:
        super().__init__(renderer, period)
        self._inventory = inventory

    def _generate_parts(self) -> list[str]:
        r = self._renderer
        low_stock = [item for item in self._inventory if item["quantity"] < item["reorder_point"]]

        headers = ["SKU", "Product", "Qty", "Reorder Point", "Status"]
        rows = [
            [
                item["sku"],
                item["product"],
                item["quantity"],
                item["reorder_point"],
                "LOW STOCK" if item["quantity"] < item["reorder_point"] else "OK",
            ]
            for item in self._inventory
        ]

        return [
            r.render_title(f"Inventory Report — {self._period}"),
            r.render_subtitle("Stock Levels"),
            r.render_table(headers, rows),
            r.render_subtitle("Alerts"),
            r.render_summary({
                "Total SKUs": len(self._inventory),
                "Low Stock Items": len(low_stock),
                "Low Stock SKUs": ", ".join(i["sku"] for i in low_stock) or "None",
            }),
        ]


if __name__ == "__main__":
    print("=== Bridge Pattern: Report Rendering Engine ===\n")

    period = ReportPeriod(date(2024, 1, 1), date(2024, 1, 31))

    sales_data = [
        {"product": "Laptop Pro 15", "units": 142, "revenue": 213000.00, "margin": 0.32},
        {"product": "Wireless Keyboard", "units": 891, "revenue": 44550.00, "margin": 0.55},
        {"product": "USB-C Hub", "units": 2340, "revenue": 70200.00, "margin": 0.61},
        {"product": "Monitor 27\"", "units": 78,  "revenue": 93600.00, "margin": 0.28},
    ]

    inventory = [
        {"sku": "LAP-001", "product": "Laptop Pro 15",   "quantity": 23,  "reorder_point": 50},
        {"sku": "KEY-022", "product": "Wireless Keyboard","quantity": 340, "reorder_point": 100},
        {"sku": "HUB-007", "product": "USB-C Hub",        "quantity": 12,  "reorder_point": 200},
        {"sku": "MON-031", "product": "Monitor 27\"",     "quantity": 55,  "reorder_point": 30},
    ]

    renderers = [
        ("Plain Text", PlainTextRenderer()),
        ("HTML",       HTMLRenderer()),
        ("CSV",        CSVRenderer()),
    ]

    # SalesReport × each renderer
    for renderer_name, renderer in renderers:
        print(f"\n{'#' * 60}")
        print(f"# Sales Report rendered as {renderer_name}")
        print(f"{'#' * 60}")
        report = SalesReport(renderer, period, sales_data)
        print(report.generate())

    # Same InventoryReport, swap renderer at runtime
    print(f"\n{'#' * 60}")
    print("# Inventory Report — renderer swapped at runtime (HTML → Text)")
    print(f"{'#' * 60}")
    inv_report = InventoryReport(HTMLRenderer(), period, inventory)
    print("Initially HTML:")
    print(inv_report.generate()[:200], "...")
    inv_report.renderer = PlainTextRenderer()   # Bridge: swap implementor
    print("\nAfter swap to Plain Text:")
    print(inv_report.generate())
