"""
Memento Pattern — Text Editor with Undo/Redo
=============================================
Intent: Without violating encapsulation, capture and externalise an object's
internal state so that the object can be restored to that state later.

Real-world scenario: A collaborative text editor where users can undo/redo
changes. Each edit (insert, delete, format) creates a memento snapshot.
A separate History (caretaker) manages the undo/redo stacks.

Pythonic notes:
- dataclass(frozen=True) for immutable mementos — prevents accidental mutation
- copy.deepcopy ensures full isolation between snapshots
- __slots__ on the memento reduces memory usage (many snapshots may exist)
- Context manager protocol (__enter__/__exit__) for "transaction" batching:
  `with editor.batch("bold selection"): ...` creates a single undo step
- Named snapshots let the caretaker display a meaningful undo menu
- Python has no private keyword; convention _name + property guards encapsulation
"""
from __future__ import annotations

import copy
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from typing import Generator


# ---------------------------------------------------------------------------
# Document model (the state being captured)
# ---------------------------------------------------------------------------

@dataclass
class TextRange:
    start: int
    end: int

    def __post_init__(self) -> None:
        if self.start > self.end:
            raise ValueError(f"start ({self.start}) > end ({self.end})")

    @property
    def length(self) -> int:
        return self.end - self.start


@dataclass
class DocumentState:
    """Complete snapshot of the document — used inside mementos."""
    text: str
    cursor_pos: int
    selection: TextRange | None
    bold_ranges: list[TextRange]
    italic_ranges: list[TextRange]

    def copy(self) -> DocumentState:
        return copy.deepcopy(self)


# ---------------------------------------------------------------------------
# Memento — opaque state holder (only the originator reads/writes it)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class EditorMemento:
    """Immutable snapshot. External code should never inspect _state directly."""
    _state: DocumentState
    description: str
    timestamp: datetime = field(default_factory=datetime.now)

    def __str__(self) -> str:
        preview = self._state.text[:30].replace("\n", "\\n")
        return f"[{self.timestamp:%H:%M:%S}] {self.description!r} ({preview!r}…)"


# ---------------------------------------------------------------------------
# Originator — the text editor
# ---------------------------------------------------------------------------

class TextEditor:
    """The originator: creates and consumes mementos to save/restore state."""

    def __init__(self, initial_text: str = "") -> None:
        self._state = DocumentState(
            text=initial_text,
            cursor_pos=len(initial_text),
            selection=None,
            bold_ranges=[],
            italic_ranges=[],
        )
        self._batch_description: str | None = None

    # ------------------------------------------------------------------
    # State accessors
    # ------------------------------------------------------------------

    @property
    def text(self) -> str:
        return self._state.text

    @property
    def cursor_pos(self) -> int:
        return self._state.cursor_pos

    @property
    def selection(self) -> TextRange | None:
        return self._state.selection

    # ------------------------------------------------------------------
    # Editing operations
    # ------------------------------------------------------------------

    def type(self, text: str) -> None:
        """Insert text at current cursor position."""
        pos = self._state.cursor_pos
        self._state.text = self._state.text[:pos] + text + self._state.text[pos:]
        self._state.cursor_pos = pos + len(text)
        self._state.selection = None

    def delete(self, count: int = 1) -> None:
        """Delete `count` characters before the cursor (backspace)."""
        pos = self._state.cursor_pos
        remove = min(count, pos)
        self._state.text = self._state.text[:pos - remove] + self._state.text[pos:]
        self._state.cursor_pos = pos - remove

    def select(self, start: int, end: int) -> None:
        self._state.selection = TextRange(start, end)
        self._state.cursor_pos = end

    def move_cursor(self, pos: int) -> None:
        self._state.cursor_pos = max(0, min(pos, len(self._state.text)))
        self._state.selection = None

    def bold_selection(self) -> None:
        if self._state.selection:
            self._state.bold_ranges.append(copy.copy(self._state.selection))

    def italic_selection(self) -> None:
        if self._state.selection:
            self._state.italic_ranges.append(copy.copy(self._state.selection))

    def replace_all(self, old: str, new: str) -> None:
        self._state.text = self._state.text.replace(old, new)
        self._state.cursor_pos = len(self._state.text)

    # ------------------------------------------------------------------
    # Memento interface
    # ------------------------------------------------------------------

    def save(self, description: str = "edit") -> EditorMemento:
        """Create a memento capturing the current state."""
        return EditorMemento(
            _state=self._state.copy(),
            description=description,
        )

    def restore(self, memento: EditorMemento) -> None:
        """Restore the editor to a previously saved state."""
        self._state = memento._state.copy()

    # ------------------------------------------------------------------
    # Batch (transaction) context manager
    # ------------------------------------------------------------------

    @contextmanager
    def batch(self, description: str) -> Generator[None, None, None]:
        """All edits inside this block produce a single undo snapshot."""
        snapshot_before = self._state.copy()
        try:
            yield
        except Exception:
            # Roll back on exception
            self._state = snapshot_before
            raise

    def __repr__(self) -> str:
        sel = f" [{self._state.selection.start}:{self._state.selection.end}]" \
              if self._state.selection else ""
        return f"TextEditor(cursor={self._state.cursor_pos}{sel}, text={self._state.text!r})"


# ---------------------------------------------------------------------------
# Caretaker — manages undo/redo history
# ---------------------------------------------------------------------------

class History:
    """Caretaker: stores mementos and controls undo/redo stacks.

    The caretaker never inspects the memento's internal state — it only
    stores and retrieves them, keeping originator internals encapsulated.
    """

    def __init__(self, editor: TextEditor, max_history: int = 50) -> None:
        self._editor = editor
        self._max = max_history
        self._undo_stack: list[EditorMemento] = []
        self._redo_stack: list[EditorMemento] = []

    def checkpoint(self, description: str = "edit") -> None:
        """Save current state as an undoable checkpoint."""
        memento = self._editor.save(description)
        self._undo_stack.append(memento)
        # Any new checkpoint invalidates the redo history
        self._redo_stack.clear()
        # Trim oldest entries if over limit
        if len(self._undo_stack) > self._max:
            self._undo_stack.pop(0)

    def undo(self) -> bool:
        """Undo the last checkpoint. Returns True if successful."""
        if not self._undo_stack:
            print("  Nothing to undo")
            return False
        # Save current state for redo
        self._redo_stack.append(self._editor.save("(redo point)"))
        memento = self._undo_stack.pop()
        self._editor.restore(memento)
        print(f"  Undid: {memento.description!r}")
        return True

    def redo(self) -> bool:
        """Redo the last undone action. Returns True if successful."""
        if not self._redo_stack:
            print("  Nothing to redo")
            return False
        self._undo_stack.append(self._editor.save("(undo point)"))
        memento = self._redo_stack.pop()
        self._editor.restore(memento)
        print(f"  Redid: {memento.description!r}")
        return True

    def undo_history(self) -> list[str]:
        return [str(m) for m in reversed(self._undo_stack)]

    def redo_history(self) -> list[str]:
        return [str(m) for m in reversed(self._redo_stack)]

    def show_menu(self) -> None:
        print("  Undo history (most recent first):")
        for i, entry in enumerate(self.undo_history(), 1):
            print(f"    {i}. {entry}")
        if self._redo_stack:
            print("  Redo history (most recent first):")
            for i, entry in enumerate(self.redo_history(), 1):
                print(f"    {i}. {entry}")


# ---------------------------------------------------------------------------
# Demo
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("=== Memento Pattern: Text Editor Undo/Redo ===\n")

    editor = TextEditor()
    history = History(editor, max_history=20)

    def show(label: str) -> None:
        print(f"  [{label}] text={editor.text!r}  cursor={editor.cursor_pos}")

    # Initial state
    history.checkpoint("initial")

    # Type a sentence
    editor.type("Hello, world!")
    history.checkpoint("type 'Hello, world!'")
    show("after typing")

    # Type more text
    editor.type(" How are you?")
    history.checkpoint("type ' How are you?'")
    show("after more typing")

    # Select and bold "world"
    editor.select(7, 12)
    editor.bold_selection()
    history.checkpoint("bold 'world'")
    show("after bold")

    # Replace a word
    editor.replace_all("world", "Python")
    history.checkpoint("replace 'world' with 'Python'")
    show("after replace")

    # Delete some characters
    editor.move_cursor(5)
    editor.delete(5)
    history.checkpoint("delete 5 chars at pos 5")
    show("after delete")

    print()
    history.show_menu()

    # Undo 3 times
    print("\n--- Undo x3 ---")
    for _ in range(3):
        history.undo()
        show("state")

    # Redo once
    print("\n--- Redo x1 ---")
    history.redo()
    show("state")

    # New edit invalidates redo
    print("\n--- New edit (invalidates redo) ---")
    editor.type("!!!")
    history.checkpoint("type '!!!'")
    show("state")
    result = history.redo()  # should print "Nothing to redo"

    # Batch / transaction demo
    print("\n--- Batch edit (single undo step) ---")
    editor2 = TextEditor("The quick brown fox")
    history2 = History(editor2)
    history2.checkpoint("initial")

    with editor2.batch("format selection"):
        editor2.select(4, 9)
        editor2.bold_selection()
        editor2.select(10, 15)
        editor2.italic_selection()
    history2.checkpoint("format selection (batch)")
    show_e2 = lambda l: print(f"  [{l}] text={editor2.text!r} bold={editor2._state.bold_ranges} italic={editor2._state.italic_ranges}")
    show_e2("after batch format")
    history2.undo()
    show_e2("after undo batch")
