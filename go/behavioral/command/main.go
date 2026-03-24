package main

import (
	"fmt"
	"strings"
)

// Command Pattern
// Scenario: Text editor with undo/redo support
// Problem: A text editor needs to support arbitrary editing operations (insert,
// delete, replace, format) with full undo/redo history. Callers (menus, keyboard
// shortcuts, macros) should not know the internals of each operation, and operations
// should be replayable and reversible without tight coupling to the document state.
//
// Go approach: Command is a small interface with Execute/Undo methods. Each concrete
// command captures everything needed to execute and reverse itself at construction
// time (closure-style). A CommandHistory stack drives undo/redo. Functional commands
// (closures implementing the interface) are shown alongside struct-based ones to
// illustrate Go's flexibility.

// ---------- Document (Receiver) ----------

// Document is the receiver that commands act on.
type Document struct {
	content []rune
	name    string
}

func NewDocument(name, content string) *Document {
	return &Document{name: name, content: []rune(content)}
}

func (d *Document) Content() string { return string(d.content) }
func (d *Document) Len() int        { return len(d.content) }

func (d *Document) insert(pos int, text string) {
	runes := []rune(text)
	rest := make([]rune, len(d.content)-pos)
	copy(rest, d.content[pos:])
	d.content = append(d.content[:pos], append(runes, rest...)...)
}

func (d *Document) delete(pos, length int) string {
	deleted := string(d.content[pos : pos+length])
	d.content = append(d.content[:pos], d.content[pos+length:]...)
	return deleted
}

// ---------- Command interface ----------

type Command interface {
	Execute() error
	Undo() error
	Description() string
}

// ---------- Concrete Commands ----------

// InsertCommand inserts text at a position.
type InsertCommand struct {
	doc  *Document
	pos  int
	text string
}

func NewInsertCommand(doc *Document, pos int, text string) *InsertCommand {
	return &InsertCommand{doc: doc, pos: pos, text: text}
}

func (c *InsertCommand) Execute() error {
	if c.pos < 0 || c.pos > c.doc.Len() {
		return fmt.Errorf("insert: position %d out of range [0, %d]", c.pos, c.doc.Len())
	}
	c.doc.insert(c.pos, c.text)
	return nil
}

func (c *InsertCommand) Undo() error {
	c.doc.delete(c.pos, len([]rune(c.text)))
	return nil
}

func (c *InsertCommand) Description() string {
	return fmt.Sprintf("Insert %q at %d", c.text, c.pos)
}

// DeleteCommand deletes a range of characters.
type DeleteCommand struct {
	doc     *Document
	pos     int
	length  int
	deleted string // captured on Execute for Undo
}

func NewDeleteCommand(doc *Document, pos, length int) *DeleteCommand {
	return &DeleteCommand{doc: doc, pos: pos, length: length}
}

func (c *DeleteCommand) Execute() error {
	if c.pos < 0 || c.pos+c.length > c.doc.Len() {
		return fmt.Errorf("delete: range [%d, %d) out of bounds", c.pos, c.pos+c.length)
	}
	c.deleted = c.doc.delete(c.pos, c.length)
	return nil
}

func (c *DeleteCommand) Undo() error {
	c.doc.insert(c.pos, c.deleted)
	return nil
}

func (c *DeleteCommand) Description() string {
	return fmt.Sprintf("Delete %d chars at %d", c.length, c.pos)
}

// ReplaceCommand replaces all occurrences of a substring.
type ReplaceCommand struct {
	doc      *Document
	old, new string
	snapshot string // full content before replace (for undo)
}

func NewReplaceCommand(doc *Document, old, new string) *ReplaceCommand {
	return &ReplaceCommand{doc: doc, old: old, new: new}
}

func (c *ReplaceCommand) Execute() error {
	c.snapshot = c.doc.Content()
	c.doc.content = []rune(strings.ReplaceAll(c.doc.Content(), c.old, c.new))
	return nil
}

func (c *ReplaceCommand) Undo() error {
	c.doc.content = []rune(c.snapshot)
	return nil
}

func (c *ReplaceCommand) Description() string {
	return fmt.Sprintf("Replace %q -> %q", c.old, c.new)
}

// MacroCommand groups multiple commands into a single undoable operation.
type MacroCommand struct {
	commands []Command
	name     string
}

func NewMacroCommand(name string, cmds ...Command) *MacroCommand {
	return &MacroCommand{name: name, commands: cmds}
}

func (m *MacroCommand) Execute() error {
	for i, cmd := range m.commands {
		if err := cmd.Execute(); err != nil {
			// Roll back already-executed commands.
			for j := i - 1; j >= 0; j-- {
				_ = m.commands[j].Undo()
			}
			return fmt.Errorf("macro %q step %d: %w", m.name, i, err)
		}
	}
	return nil
}

func (m *MacroCommand) Undo() error {
	// Undo in reverse order.
	for i := len(m.commands) - 1; i >= 0; i-- {
		if err := m.commands[i].Undo(); err != nil {
			return err
		}
	}
	return nil
}

func (m *MacroCommand) Description() string {
	return fmt.Sprintf("Macro(%s, %d steps)", m.name, len(m.commands))
}

// ---------- CommandHistory (Invoker) ----------

// CommandHistory is the invoker that executes commands and maintains undo/redo stacks.
type CommandHistory struct {
	done   []Command
	undone []Command
}

func (h *CommandHistory) Execute(cmd Command) error {
	if err := cmd.Execute(); err != nil {
		return err
	}
	h.done = append(h.done, cmd)
	h.undone = nil // any redo stack is cleared by a new action
	fmt.Printf("  [exec] %s\n", cmd.Description())
	return nil
}

func (h *CommandHistory) Undo() error {
	if len(h.done) == 0 {
		return fmt.Errorf("nothing to undo")
	}
	cmd := h.done[len(h.done)-1]
	h.done = h.done[:len(h.done)-1]
	if err := cmd.Undo(); err != nil {
		return err
	}
	h.undone = append(h.undone, cmd)
	fmt.Printf("  [undo] %s\n", cmd.Description())
	return nil
}

func (h *CommandHistory) Redo() error {
	if len(h.undone) == 0 {
		return fmt.Errorf("nothing to redo")
	}
	cmd := h.undone[len(h.undone)-1]
	h.undone = h.undone[:len(h.undone)-1]
	if err := cmd.Execute(); err != nil {
		return err
	}
	h.done = append(h.done, cmd)
	fmt.Printf("  [redo] %s\n", cmd.Description())
	return nil
}

func (h *CommandHistory) HistorySummary() string {
	names := make([]string, len(h.done))
	for i, c := range h.done {
		names[i] = c.Description()
	}
	return strings.Join(names, " -> ")
}

// ---------- main ----------

func main() {
	fmt.Println("=== Command Pattern: Text Editor with Undo/Redo ===\n")

	doc := NewDocument("notes.txt", "Hello world")
	history := &CommandHistory{}

	show := func(label string) {
		fmt.Printf("  [%s] content: %q\n", label, doc.Content())
	}

	show("initial")

	// Execute a series of edits.
	fmt.Println("\n--- Executing commands ---")
	_ = history.Execute(NewInsertCommand(doc, 5, ","))
	show("after insert comma")

	_ = history.Execute(NewReplaceCommand(doc, "world", "Go"))
	show("after replace")

	_ = history.Execute(NewDeleteCommand(doc, 0, 6))
	show("after delete")

	// Undo back to original.
	fmt.Println("\n--- Undo x3 ---")
	_ = history.Undo()
	show("undo delete")
	_ = history.Undo()
	show("undo replace")
	_ = history.Undo()
	show("undo insert")

	// Redo
	fmt.Println("\n--- Redo x2 ---")
	_ = history.Redo()
	show("redo insert")
	_ = history.Redo()
	show("redo replace")

	// Macro command
	fmt.Println("\n--- Macro command ---")
	doc2 := NewDocument("report.txt", "Draft report content here.")
	history2 := &CommandHistory{}
	macro := NewMacroCommand("format-header",
		NewInsertCommand(doc2, 0, "# "),
		NewReplaceCommand(doc2, "Draft", "Final"),
	)
	_ = history2.Execute(macro)
	fmt.Printf("  After macro: %q\n", doc2.Content())
	_ = history2.Undo()
	fmt.Printf("  After macro undo: %q\n", doc2.Content())

	// History summary
	fmt.Println("\n--- History summary ---")
	fmt.Println(" ", history.HistorySummary())
}
