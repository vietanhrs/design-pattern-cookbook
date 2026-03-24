"""
Flyweight Pattern — Text Editor Character Rendering
====================================================
Intent: Use sharing to efficiently support a large number of fine-grained objects.

Real-world scenario: A text editor renders millions of characters. Each character
object would be huge if it stored its own font, size, color, etc. Flyweight
separates the intrinsic (shared) state (glyph shape, font metrics) from the
extrinsic (context-specific) state (position, selection state).

Also shown: Connection pool as a Flyweight variant.

Pythonic notes:
- __slots__ dramatically reduces per-instance memory (shown with before/after)
- sys.intern() for string interning (Python's built-in flyweight for strings)
- weakref for pools that don't prevent garbage collection
- functools.lru_cache is Python's built-in flyweight for function results
"""
from __future__ import annotations

import functools
import sys
import time
import weakref
from dataclasses import dataclass
from typing import ClassVar


# ---------------------------------------------------------------------------
# Text Editor Flyweight
# ---------------------------------------------------------------------------

@dataclass(frozen=True)  # frozen → hashable → can be dict key / set member
class GlyphStyle:
    """Intrinsic (shared) state — the flyweight object.

    Frozen dataclass gives us __hash__ and __eq__ for free,
    making it safe to use as a dict key and in sets.
    """
    font_family: str
    font_size: int      # points
    bold: bool
    italic: bool
    color: str          # hex

    @functools.cached_property
    def metrics(self) -> dict[str, float]:
        """Simulated font metrics (would be loaded from font file once)."""
        base = self.font_size * (1.2 if self.bold else 1.0)
        return {
            "ascent": base * 0.8,
            "descent": base * 0.2,
            "advance_width": base * 0.6,
        }


class GlyphStyleFactory:
    """Flyweight factory — ensures only one GlyphStyle per unique style combination."""

    _pool: ClassVar[dict[tuple, GlyphStyle]] = {}
    _hits: ClassVar[int] = 0
    _misses: ClassVar[int] = 0

    @classmethod
    def get(
        cls,
        font_family: str = "Arial",
        font_size: int = 12,
        bold: bool = False,
        italic: bool = False,
        color: str = "#000000",
    ) -> GlyphStyle:
        key = (font_family, font_size, bold, italic, color)
        if key not in cls._pool:
            cls._misses += 1
            cls._pool[key] = GlyphStyle(font_family, font_size, bold, italic, color)
            print(f"  [GlyphFactory] Created new style: {key}")
        else:
            cls._hits += 1
        return cls._pool[key]

    @classmethod
    def pool_stats(cls) -> str:
        total = cls._hits + cls._misses
        return (
            f"Pool size: {len(cls._pool)} unique styles, "
            f"Hits: {cls._hits}/{total} ({cls._hits/total*100:.1f}% reuse)"
        )


class CharacterGlyph:
    """Context (extrinsic state) — one per character on screen.

    Stores only position and the CHARACTER (not the style — that's the flyweight).
    This is what would be created millions of times.
    """
    __slots__ = ("char", "x", "y", "selected", "_style")  # slots reduce memory ~3x

    def __init__(self, char: str, x: float, y: float, style: GlyphStyle) -> None:
        self.char = char
        self.x = x
        self.y = y
        self.selected = False
        self._style = style  # reference to shared flyweight, not a copy

    def render(self) -> str:
        sel = "[SEL]" if self.selected else ""
        return (
            f"'{self.char}' @({self.x:.0f},{self.y:.0f}) "
            f"{self._style.font_family} {self._style.font_size}pt "
            f"{'B' if self._style.bold else ''}{'I' if self._style.italic else ''}"
            f"{sel}"
        )

    @property
    def advance_width(self) -> float:
        return self._style.metrics["advance_width"]


class TextDocument:
    """A document containing character glyphs — uses flyweight for styles."""

    def __init__(self) -> None:
        self._glyphs: list[CharacterGlyph] = []

    def insert_text(
        self,
        text: str,
        start_x: float,
        y: float,
        font_family: str = "Arial",
        font_size: int = 12,
        bold: bool = False,
        italic: bool = False,
        color: str = "#000000",
    ) -> None:
        style = GlyphStyleFactory.get(font_family, font_size, bold, italic, color)
        x = start_x
        for char in text:
            glyph = CharacterGlyph(char, x, y, style)
            self._glyphs.append(glyph)
            x += style.metrics["advance_width"]

    def render_line(self, start: int, end: int) -> None:
        for g in self._glyphs[start:end]:
            print(f"  {g.render()}")

    def memory_stats(self) -> str:
        unique_styles = {id(g._style) for g in self._glyphs}
        return (
            f"Glyphs: {len(self._glyphs):,}, "
            f"Unique styles in use: {len(unique_styles)}"
        )


# ---------------------------------------------------------------------------
# Memory comparison: with vs without flyweight
# ---------------------------------------------------------------------------

class HeavyCharacter:
    """WITHOUT flyweight — every char stores its own full style."""

    def __init__(self, char: str, x: float, y: float,
                 font_family: str, font_size: int, bold: bool,
                 italic: bool, color: str) -> None:
        self.char = char
        self.x = x
        self.y = y
        self.font_family = font_family
        self.font_size = font_size
        self.bold = bold
        self.italic = italic
        self.color = color


class LightCharacter:
    """WITH flyweight — only stores position and reference to shared style."""
    __slots__ = ("char", "x", "y", "_style_ref")

    def __init__(self, char: str, x: float, y: float, style: GlyphStyle) -> None:
        self.char = char
        self.x = x
        self.y = y
        self._style_ref = style


# ---------------------------------------------------------------------------
# Connection Pool Flyweight
# ---------------------------------------------------------------------------

class DatabaseConnection:
    """Simulated DB connection — expensive to create."""

    _count: ClassVar[int] = 0

    def __init__(self, dsn: str) -> None:
        DatabaseConnection._count += 1
        self.id = DatabaseConnection._count
        self.dsn = dsn
        self.in_use = False
        print(f"  [DB] Created connection #{self.id} to {dsn}")

    def execute(self, query: str) -> list[dict]:
        return [{"row": 1, "query": query[:30]}]

    def close(self) -> None:
        print(f"  [DB] Connection #{self.id} closed")


class ConnectionPool:
    """Flyweight pool for DB connections.

    Connections are the flyweight objects — shared across multiple callers,
    but only one caller uses a given connection at a time.
    """

    def __init__(self, dsn: str, max_size: int = 5) -> None:
        self._dsn = dsn
        self._max = max_size
        self._idle: list[DatabaseConnection] = []
        self._active: set[int] = set()

    def acquire(self) -> DatabaseConnection:
        if self._idle:
            conn = self._idle.pop()
            conn.in_use = True
            self._active.add(conn.id)
            print(f"  [Pool] Reusing connection #{conn.id}")
            return conn
        if len(self._active) >= self._max:
            raise RuntimeError(f"Connection pool exhausted (max={self._max})")
        conn = DatabaseConnection(self._dsn)
        conn.in_use = True
        self._active.add(conn.id)
        return conn

    def release(self, conn: DatabaseConnection) -> None:
        conn.in_use = False
        self._active.discard(conn.id)
        self._idle.append(conn)
        print(f"  [Pool] Released connection #{conn.id} back to pool")

    def stats(self) -> str:
        return f"Pool: {len(self._idle)} idle, {len(self._active)} active"


if __name__ == "__main__":
    print("=== Flyweight Pattern: Text Editor & Connection Pool ===\n")

    # --- Text Editor ---
    print("--- Text Document with Flyweight Styles ---\n")

    doc = TextDocument()
    doc.insert_text("Hello, World!", 10, 10)
    doc.insert_text("def fibonacci(n):", 10, 30, font_family="Courier New", font_size=11, color="#000080")
    doc.insert_text("    return n if n < 2 else fibonacci(n-1) + fibonacci(n-2)", 10, 48, font_family="Courier New", font_size=11, color="#000080")
    doc.insert_text("Important!", 10, 80, bold=True, color="#CC0000")
    # These strings reuse existing styles (flyweight cache hits)
    doc.insert_text("More body text.", 10, 100)
    doc.insert_text("Another bold line.", 10, 120, bold=True, color="#CC0000")

    print("First few glyphs:")
    doc.render_line(0, 5)
    print(f"\n{doc.memory_stats()}")
    print(GlyphStyleFactory.pool_stats())

    # --- Memory comparison ---
    print("\n--- Memory: With vs Without Flyweight (10,000 chars) ---")
    N = 10_000
    styles = ["regular"] * 7000 + ["bold"] * 2000 + ["code"] * 1000

    # WITHOUT flyweight
    heavy_chars = []
    for i, s in enumerate(styles):
        heavy_chars.append(HeavyCharacter(
            char="a", x=float(i), y=0.0,
            font_family="Courier New" if s == "code" else "Arial",
            font_size=11 if s == "code" else 12,
            bold=(s == "bold"), italic=False,
            color="#000080" if s == "code" else "#000000",
        ))
    heavy_size = sys.getsizeof(heavy_chars[0]) * N

    # WITH flyweight
    regular_style = GlyphStyleFactory.get()
    bold_style = GlyphStyleFactory.get(bold=True)
    code_style = GlyphStyleFactory.get(font_family="Courier New", font_size=11, color="#000080")
    style_map = {"regular": regular_style, "bold": bold_style, "code": code_style}

    light_chars = [LightCharacter("a", float(i), 0.0, style_map[s]) for i, s in enumerate(styles)]
    light_size = sys.getsizeof(light_chars[0]) * N + sys.getsizeof(regular_style) + sys.getsizeof(bold_style) + sys.getsizeof(code_style)

    print(f"  Without flyweight: ~{heavy_size:,} bytes ({heavy_size//1024} KB)")
    print(f"  With flyweight:    ~{light_size:,} bytes ({light_size//1024} KB)")
    print(f"  Memory saved: ~{(1 - light_size/heavy_size)*100:.0f}%")

    # --- Connection Pool ---
    print("\n--- Connection Pool Flyweight ---\n")
    pool = ConnectionPool("postgresql://localhost/mydb", max_size=3)

    # Acquire 3 connections
    conns = [pool.acquire() for _ in range(3)]
    print(f"  {pool.stats()}")

    # Release one and re-acquire (reuse)
    pool.release(conns[0])
    print(f"  {pool.stats()}")
    conn_reused = pool.acquire()  # Should reuse, not create new
    print(f"  Reused? {conn_reused.id == conns[0].id}")

    for c in [conn_reused, conns[1], conns[2]]:
        pool.release(c)
    print(f"  Final: {pool.stats()}")
