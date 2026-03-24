"""
Command Pattern — Text Editor with Undo/Redo
============================================
Intent: Encapsulate a request as an object, thereby letting you parameterize
clients with different requests, queue or log requests, and support undoable
operations.

Real-world scenario: A collaborative text editor where every action (insert,
delete, format, find-replace) is a Command object. This enables undo/redo,
macro recording, operation logging, and remote collaboration sync.

Pythonic notes:
- Commands as dataclasses (immutable, serializable)
- History as a deque for efficient push/pop on both ends
- __call__ makes command objects callable (can be used as callbacks)
- Macro recording composites multiple commands
"""
from __future__ import annotations

import abc
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


# ---------------------------------------------------------------------------
# Receiver — the document being edited
# ---------------------------------------------------------------------------

class TextBuffer:
    """The document content. Commands operate on this."""

    def __init__(self, content: str = "") -> None:
        self._content = list(content)  # list of chars for O(1) insert/delete
        self._cursors: dict[str, int] = {"main": 0}

    @property
    def text(self) -> str:
        return "".join(self._content)

    @property
    def cursor(self) -> int:
        return self._cursors["main"]

    @cursor.setter
    def cursor(self, pos: int) -> None:
        self._cursors["main"] = max(0, min(pos, len(self._content)))

    def insert(self, pos: int, text: str) -> None:
        for i, ch in enumerate(text):
            self._content.insert(pos + i, ch)
        self.cursor = pos + len(text)

    def delete(self, pos: int, length: int) -> str:
        deleted = "".join(self._content[pos : pos + length])
        del self._content[pos : pos + length]
        self.cursor = min(pos, len(self._content))
        return deleted

    def get_range(self, start: int, end: int) -> str:
        return "".join(self._content[start:end])

    def find(self, text: str, start: int = 0) -> int:
        """Returns index of first occurrence of text from start, or -1."""
        full = self.text
        return full.find(text, start)

    def __len__(self) -> int:
        return len(self._content)

    def __repr__(self) -> str:
        text = self.text
        if len(text) > 60:
            text = text[:57] + "..."
        return f"TextBuffer({text!r}, cursor={self.cursor})"


# ---------------------------------------------------------------------------
# Command interface and concrete commands
# ---------------------------------------------------------------------------

class Command(abc.ABC):
    """Abstract command: execute and undo."""

    created_at: datetime = field(default_factory=datetime.now)

    @abc.abstractmethod
    def execute(self, buffer: TextBuffer) -> None: ...

    @abc.abstractmethod
    def undo(self, buffer: TextBuffer) -> None: ...

    @abc.abstractmethod
    def description(self) -> str: ...

    def __call__(self, buffer: TextBuffer) -> None:
        """Make commands callable — usable as callbacks."""
        self.execute(buffer)


@dataclass
class InsertCommand(Command):
    """Insert text at a given position."""
    position: int
    text: str
    _prev_cursor: int = field(default=0, init=False, repr=False)

    def execute(self, buffer: TextBuffer) -> None:
        self._prev_cursor = buffer.cursor
        buffer.insert(self.position, self.text)

    def undo(self, buffer: TextBuffer) -> None:
        buffer.delete(self.position, len(self.text))
        buffer.cursor = self._prev_cursor

    def description(self) -> str:
        preview = self.text[:20].replace("\n", "\\n")
        return f"Insert {len(self.text)} chars at {self.position}: {preview!r}"


@dataclass
class DeleteCommand(Command):
    """Delete a range of characters."""
    position: int
    length: int
    _deleted_text: str = field(default="", init=False, repr=False)
    _prev_cursor: int = field(default=0, init=False, repr=False)

    def execute(self, buffer: TextBuffer) -> None:
        self._prev_cursor = buffer.cursor
        self._deleted_text = buffer.delete(self.position, self.length)

    def undo(self, buffer: TextBuffer) -> None:
        buffer.insert(self.position, self._deleted_text)
        buffer.cursor = self._prev_cursor

    def description(self) -> str:
        return f"Delete {self.length} chars at {self.position}"


@dataclass
class ReplaceAllCommand(Command):
    """Find and replace all occurrences of a string."""
    find: str
    replace: str
    _replacements: list[tuple[int, int, str]] = field(default_factory=list, init=False, repr=False)

    def execute(self, buffer: TextBuffer) -> None:
        self._replacements = []
        offset = 0
        pos = buffer.find(self.find)
        while pos != -1:
            actual_pos = pos + offset
            buffer.delete(actual_pos, len(self.find))
            buffer.insert(actual_pos, self.replace)
            self._replacements.append((actual_pos, len(self.replace), self.find))
            offset += len(self.replace) - len(self.find)
            pos = buffer.text.find(self.find, actual_pos + len(self.replace))

    def undo(self, buffer: TextBuffer) -> None:
        # Reverse order to avoid position drift
        for pos, rep_len, orig in reversed(self._replacements):
            buffer.delete(pos, rep_len)
            buffer.insert(pos, orig)

    def description(self) -> str:
        return f"Replace all {self.find!r} → {self.replace!r} ({len(self._replacements)} occurrences)"


@dataclass
class MoveCursorCommand(Command):
    """Move the cursor to a position."""
    position: int
    _prev_cursor: int = field(default=0, init=False, repr=False)

    def execute(self, buffer: TextBuffer) -> None:
        self._prev_cursor = buffer.cursor
        buffer.cursor = self.position

    def undo(self, buffer: TextBuffer) -> None:
        buffer.cursor = self._prev_cursor

    def description(self) -> str:
        return f"Move cursor to {self.position}"


class MacroCommand(Command):
    """Composite: groups multiple commands into one undoable action."""

    def __init__(self, name: str, commands: list[Command] | None = None) -> None:
        self._name = name
        self._commands: list[Command] = commands or []

    def add(self, cmd: Command) -> MacroCommand:
        self._commands.append(cmd)
        return self

    def execute(self, buffer: TextBuffer) -> None:
        for cmd in self._commands:
            cmd.execute(buffer)

    def undo(self, buffer: TextBuffer) -> None:
        for cmd in reversed(self._commands):
            cmd.undo(buffer)

    def description(self) -> str:
        return f"Macro '{self._name}' ({len(self._commands)} commands)"


# ---------------------------------------------------------------------------
# Invoker — the editor that manages command history
# ---------------------------------------------------------------------------

class TextEditor:
    """Invoker: manages execution and history of commands.

    Maintains separate undo/redo stacks. Executing a new command
    clears the redo stack (standard editor behavior).
    """

    MAX_HISTORY = 100

    def __init__(self, initial_content: str = "") -> None:
        self._buffer = TextBuffer(initial_content)
        self._undo_stack: deque[Command] = deque(maxlen=self.MAX_HISTORY)
        self._redo_stack: deque[Command] = deque()
        self._macro: MacroCommand | None = None
        self._recording = False

    def execute(self, command: Command) -> None:
        """Execute a command and push to undo stack."""
        if self._recording and self._macro is not None:
            self._macro.add(command)
        command.execute(self._buffer)
        self._undo_stack.append(command)
        self._redo_stack.clear()  # new action invalidates redo history
        print(f"  [EXEC] {command.description()}")

    def undo(self) -> bool:
        if not self._undo_stack:
            print("  [UNDO] Nothing to undo")
            return False
        command = self._undo_stack.pop()
        command.undo(self._buffer)
        self._redo_stack.append(command)
        print(f"  [UNDO] {command.description()}")
        return True

    def redo(self) -> bool:
        if not self._redo_stack:
            print("  [REDO] Nothing to redo")
            return False
        command = self._redo_stack.pop()
        command.execute(self._buffer)
        self._undo_stack.append(command)
        print(f"  [REDO] {command.description()}")
        return True

    def start_macro(self, name: str) -> None:
        self._macro = MacroCommand(name)
        self._recording = True
        print(f"  [MACRO] Recording '{name}'...")

    def stop_macro(self) -> MacroCommand | None:
        if not self._recording or self._macro is None:
            return None
        macro = self._macro
        self._recording = False
        self._macro = None
        print(f"  [MACRO] Stopped. Recorded {len(macro._commands)} commands.")
        return macro

    @property
    def text(self) -> str:
        return self._buffer.text

    @property
    def cursor(self) -> int:
        return self._buffer.cursor

    def status(self) -> str:
        return (
            f"Text: {self.text!r}\n"
            f"  Cursor: {self.cursor}, "
            f"Undo stack: {len(self._undo_stack)}, "
            f"Redo stack: {len(self._redo_stack)}"
        )


if __name__ == "__main__":
    print("=== Command Pattern: Text Editor with Undo/Redo ===\n")

    editor = TextEditor()

    print("--- Basic editing ---")
    editor.execute(InsertCommand(0, "Hello, World!"))
    editor.execute(InsertCommand(7, "Beautiful "))
    editor.execute(DeleteCommand(0, 7))  # delete "Hello, "
    print(f"\n{editor.status()}\n")

    print("--- Undo / Redo ---")
    editor.undo()
    print(f"  After undo: {editor.text!r}")
    editor.undo()
    print(f"  After undo: {editor.text!r}")
    editor.redo()
    print(f"  After redo: {editor.text!r}")
    editor.redo()
    print(f"  After redo: {editor.text!r}")
    print()

    print("--- Find and Replace ---")
    editor.execute(InsertCommand(len(editor.text), "\nHello Python! Hello World!"))
    print(f"  Before: {editor.text!r}")
    editor.execute(ReplaceAllCommand("Hello", "Hi"))
    print(f"  After:  {editor.text!r}")
    editor.undo()
    print(f"  Undone: {editor.text!r}")
    print()

    print("--- Macro Recording ---")
    fresh_editor = TextEditor()
    fresh_editor.start_macro("add_docstring")
    fresh_editor.execute(InsertCommand(0, '"""'))
    fresh_editor.execute(InsertCommand(3, "\nModule docstring.\n"))
    fresh_editor.execute(InsertCommand(fresh_editor._buffer.__len__(), '"""'))
    macro = fresh_editor.stop_macro()

    print(f"\n  Text after macro: {fresh_editor.text!r}")
    print(f"\n  Undoing macro in one step:")
    fresh_editor.execute(macro)  # re-execute the recorded macro
    print(f"  Text: {fresh_editor.text!r}")
    fresh_editor.undo()  # undo the entire macro at once
    print(f"  After macro undo: {fresh_editor.text!r}")
