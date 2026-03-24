package main

import (
	"fmt"
	"strings"
	"time"
)

// Memento Pattern
// Scenario: Configuration management with versioned snapshots and rollback
// Problem: A running service's configuration can be updated at any time by
// operators. When a bad config causes incidents, ops needs to roll back to
// a previous known-good state — without storing config internals outside the
// Config object itself (encapsulation must be preserved).
//
// Go approach: Config is the Originator. It exports a Save() method that
// returns an opaque Memento (a snapshot value type). The Caretaker (ConfigHistory)
// stores the memento stack and drives save/restore without understanding Config's
// internals. Since Go lacks true private nested types, we use an unexported
// configSnapshot struct; the public Memento interface exposes only metadata.

// ---------- Memento interface (opaque to caretaker) ----------

// Memento is the opaque token returned by Save. Caretakers store it but cannot
// inspect or modify the underlying config state.
type Memento interface {
	SavedAt() time.Time
	Label() string
}

// ---------- configSnapshot (private implementation of Memento) ----------

// configSnapshot holds a deep copy of Config's internal state.
// It is unexported so external code cannot reach into it.
type configSnapshot struct {
	savedAt  time.Time
	label    string
	settings map[string]string
	flags    map[string]bool
	version  int
}

func (s *configSnapshot) SavedAt() time.Time { return s.savedAt }
func (s *configSnapshot) Label() string      { return s.label }

// ---------- Config (Originator) ----------

// Config is the object whose state is snapshotted and restored.
type Config struct {
	settings map[string]string
	flags    map[string]bool
	version  int
}

func NewConfig() *Config {
	return &Config{
		settings: map[string]string{
			"log_level":      "info",
			"max_connections": "100",
			"timeout_ms":     "5000",
		},
		flags: map[string]bool{
			"feature_x": false,
			"debug_mode": false,
		},
		version: 1,
	}
}

func (c *Config) Set(key, value string) {
	c.settings[key] = value
	c.version++
}

func (c *Config) SetFlag(key string, value bool) {
	c.flags[key] = value
	c.version++
}

func (c *Config) Get(key string) (string, bool) {
	v, ok := c.settings[key]
	return v, ok
}

func (c *Config) Flag(key string) bool {
	return c.flags[key]
}

// Save creates an opaque snapshot of the current state.
func (c *Config) Save(label string) Memento {
	settingsCopy := make(map[string]string, len(c.settings))
	for k, v := range c.settings {
		settingsCopy[k] = v
	}
	flagsCopy := make(map[string]bool, len(c.flags))
	for k, v := range c.flags {
		flagsCopy[k] = v
	}
	return &configSnapshot{
		savedAt:  time.Now(),
		label:    label,
		settings: settingsCopy,
		flags:    flagsCopy,
		version:  c.version,
	}
}

// Restore applies a previously saved snapshot.
func (c *Config) Restore(m Memento) error {
	snap, ok := m.(*configSnapshot)
	if !ok {
		return fmt.Errorf("invalid memento type")
	}
	c.settings = make(map[string]string, len(snap.settings))
	for k, v := range snap.settings {
		c.settings[k] = v
	}
	c.flags = make(map[string]bool, len(snap.flags))
	for k, v := range snap.flags {
		c.flags[k] = v
	}
	c.version = snap.version
	return nil
}

func (c *Config) String() string {
	var parts []string
	for k, v := range c.settings {
		parts = append(parts, fmt.Sprintf("%s=%s", k, v))
	}
	for k, v := range c.flags {
		parts = append(parts, fmt.Sprintf("%s=%v", k, v))
	}
	return fmt.Sprintf("Config(v%d){%s}", c.version, strings.Join(parts, ", "))
}

// ---------- ConfigHistory (Caretaker) ----------

type historyEntry struct {
	memento Memento
}

// ConfigHistory manages the undo/redo stacks of mementos.
type ConfigHistory struct {
	undoStack []historyEntry
	redoStack []historyEntry
	config    *Config
}

func NewConfigHistory(cfg *Config) *ConfigHistory {
	return &ConfigHistory{config: cfg}
}

// Checkpoint saves the current config state with a label.
func (h *ConfigHistory) Checkpoint(label string) {
	m := h.config.Save(label)
	h.undoStack = append(h.undoStack, historyEntry{m})
	h.redoStack = nil // new action clears redo history
	fmt.Printf("  [history] checkpoint %q saved (v%d, %s)\n",
		label, m.(*configSnapshot).version, m.SavedAt().Format("15:04:05"))
}

// Undo reverts to the previous checkpoint.
func (h *ConfigHistory) Undo() error {
	if len(h.undoStack) == 0 {
		return fmt.Errorf("nothing to undo")
	}
	// Save current state to redo stack before undoing.
	current := h.config.Save("(pre-undo)")
	h.redoStack = append(h.redoStack, historyEntry{current})

	entry := h.undoStack[len(h.undoStack)-1]
	h.undoStack = h.undoStack[:len(h.undoStack)-1]
	if err := h.config.Restore(entry.memento); err != nil {
		return err
	}
	fmt.Printf("  [history] undone to checkpoint %q\n", entry.memento.Label())
	return nil
}

// Redo re-applies a previously undone checkpoint.
func (h *ConfigHistory) Redo() error {
	if len(h.redoStack) == 0 {
		return fmt.Errorf("nothing to redo")
	}
	// Save current state to undo stack.
	current := h.config.Save("(pre-redo)")
	h.undoStack = append(h.undoStack, historyEntry{current})

	entry := h.redoStack[len(h.redoStack)-1]
	h.redoStack = h.redoStack[:len(h.redoStack)-1]
	if err := h.config.Restore(entry.memento); err != nil {
		return err
	}
	fmt.Printf("  [history] redone to checkpoint %q\n", entry.memento.Label())
	return nil
}

// ListCheckpoints prints the undo stack labels for visibility.
func (h *ConfigHistory) ListCheckpoints() {
	fmt.Printf("  [history] undo stack (%d):\n", len(h.undoStack))
	for i, e := range h.undoStack {
		snap := e.memento.(*configSnapshot)
		fmt.Printf("    [%d] %q v%d @ %s\n", i, snap.label, snap.version, snap.savedAt.Format("15:04:05"))
	}
}

// ---------- main ----------

func main() {
	fmt.Println("=== Memento Pattern: Service Config with Rollback ===\n")

	cfg := NewConfig()
	history := NewConfigHistory(cfg)

	fmt.Println("--- Initial state ---")
	fmt.Printf("  %s\n\n", cfg)

	// Checkpoint v1 (baseline)
	history.Checkpoint("baseline")

	// Change 1: bump log level for debugging
	fmt.Println("--- Change 1: enable debug mode ---")
	cfg.Set("log_level", "debug")
	cfg.SetFlag("debug_mode", true)
	history.Checkpoint("debug-mode-enabled")
	fmt.Printf("  %s\n\n", cfg)

	// Change 2: enable experimental feature
	fmt.Println("--- Change 2: enable feature_x + reduce timeout ---")
	cfg.SetFlag("feature_x", true)
	cfg.Set("timeout_ms", "1000")
	history.Checkpoint("feature-x-enabled")
	fmt.Printf("  %s\n\n", cfg)

	// Oops — feature_x causes timeouts. Roll back.
	fmt.Println("--- Incident! Rolling back ---")
	_ = history.Undo()
	fmt.Printf("  %s\n\n", cfg)

	// Roll back further to baseline
	fmt.Println("--- Roll back to baseline ---")
	_ = history.Undo()
	fmt.Printf("  %s\n\n", cfg)

	// Redo: re-apply debug mode (keep, just drop feature_x)
	fmt.Println("--- Redo: restore debug mode ---")
	_ = history.Redo()
	fmt.Printf("  %s\n\n", cfg)

	fmt.Println("--- Checkpoint history ---")
	history.ListCheckpoints()

	// Demonstrate that memento is opaque: caretaker can't inspect config internals.
	m := cfg.Save("snapshot-for-caretaker")
	fmt.Printf("\n--- Caretaker-visible memento info ---\n")
	fmt.Printf("  Label: %q, SavedAt: %s\n", m.Label(), m.SavedAt().Format(time.RFC3339))
	// m.(*configSnapshot) would work inside this package but external packages
	// could not access configSnapshot fields — encapsulation is preserved.
}
