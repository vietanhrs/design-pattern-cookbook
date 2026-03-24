package main

import (
	"fmt"
	"strings"
	"time"
)

// Mediator Pattern
// Scenario: Real-time collaborative document editing hub
// Problem: In a collaborative editor, clients send edits, cursor moves, and
// presence updates. Without a mediator, every client would need to know about
// every other client to broadcast changes — O(n^2) coupling. Adding a new event
// type (e.g., "comment added") would require updating every client.
//
// Go approach: The Hub (mediator) is the single routing authority. Clients
// (colleagues) communicate exclusively through the hub — they register
// themselves and send events; the hub decides who receives what. Go channels
// make this natural: each client has an inbound channel; the hub fans out.
// This is the same pattern used by net/http multiplexers and Go chat servers.

// ---------- Event types ----------

type EventKind string

const (
	EventEdit     EventKind = "edit"
	EventCursor   EventKind = "cursor"
	EventPresence EventKind = "presence"
	EventComment  EventKind = "comment"
	EventLock     EventKind = "lock"
)

// Event carries a message between clients via the hub.
type Event struct {
	Kind      EventKind
	SenderID  string
	Payload   string
	Timestamp time.Time
}

func (e Event) String() string {
	return fmt.Sprintf("[%s] %s -> %s: %q", e.Timestamp.Format("15:04:05.000"), e.SenderID, e.Kind, e.Payload)
}

// ---------- Mediator interface ----------

// Mediator is the hub — the only entity colleagues talk to.
type Mediator interface {
	Register(c Colleague)
	Send(e Event)
	Notify(e Event, exclude string)
}

// ---------- Colleague interface ----------

// Colleague represents any participant that communicates via the mediator.
type Colleague interface {
	ID() string
	Receive(e Event)
	SetMediator(m Mediator)
}

// ---------- Hub (Concrete Mediator) ----------

// Hub routes events to the appropriate clients with filtering logic.
// It is the only place where routing rules live.
type Hub struct {
	clients     map[string]Colleague
	lockedBy    map[string]string // sectionID -> clientID holding the lock
	eventLog    []Event
}

func NewHub() *Hub {
	return &Hub{
		clients:  make(map[string]Colleague),
		lockedBy: make(map[string]string),
	}
}

func (h *Hub) Register(c Colleague) {
	h.clients[c.ID()] = c
	c.SetMediator(h)
	fmt.Printf("  [hub] registered client %q\n", c.ID())
}

func (h *Hub) Send(e Event) {
	e.Timestamp = time.Now()
	h.eventLog = append(h.eventLog, e)

	switch e.Kind {
	case EventLock:
		h.handleLock(e)
	case EventEdit:
		h.handleEdit(e)
	default:
		// Broadcast to all except sender.
		h.Notify(e, e.SenderID)
	}
}

func (h *Hub) handleLock(e Event) {
	parts := strings.SplitN(e.Payload, ":", 2)
	if len(parts) != 2 {
		return
	}
	action, section := parts[0], parts[1]
	switch action {
	case "acquire":
		if holder, locked := h.lockedBy[section]; locked {
			// Inform requester they cannot acquire the lock.
			if c, ok := h.clients[e.SenderID]; ok {
				c.Receive(Event{
					Kind:     EventLock,
					SenderID: "hub",
					Payload:  fmt.Sprintf("denied:%s:held_by:%s", section, holder),
				})
			}
			return
		}
		h.lockedBy[section] = e.SenderID
		h.Notify(Event{Kind: EventLock, SenderID: "hub", Payload: fmt.Sprintf("acquired:%s:by:%s", section, e.SenderID)}, "")
	case "release":
		if h.lockedBy[section] == e.SenderID {
			delete(h.lockedBy, section)
			h.Notify(Event{Kind: EventLock, SenderID: "hub", Payload: fmt.Sprintf("released:%s:by:%s", section, e.SenderID)}, "")
		}
	}
}

func (h *Hub) handleEdit(e Event) {
	// Check if the section is locked by someone else.
	section := e.Payload // simplified: payload IS the section being edited
	if holder, locked := h.lockedBy[section]; locked && holder != e.SenderID {
		if c, ok := h.clients[e.SenderID]; ok {
			c.Receive(Event{
				Kind:     EventEdit,
				SenderID: "hub",
				Payload:  fmt.Sprintf("rejected: section %q locked by %s", section, holder),
			})
		}
		return
	}
	h.Notify(e, e.SenderID)
}

// Notify broadcasts to all clients except the one with the excluded ID.
func (h *Hub) Notify(e Event, exclude string) {
	for id, c := range h.clients {
		if id != exclude {
			c.Receive(e)
		}
	}
}

func (h *Hub) Summary() {
	fmt.Printf("\n[hub] event log (%d events):\n", len(h.eventLog))
	for _, e := range h.eventLog {
		fmt.Printf("  %s\n", e)
	}
	if len(h.lockedBy) > 0 {
		fmt.Printf("[hub] active locks: %v\n", h.lockedBy)
	}
}

// ---------- EditorClient (Concrete Colleague) ----------

// EditorClient is a participant in the collaborative session.
type EditorClient struct {
	id       string
	mediator Mediator
	inbox    []Event
}

func NewEditorClient(id string) *EditorClient {
	return &EditorClient{id: id}
}

func (c *EditorClient) ID() string             { return c.id }
func (c *EditorClient) SetMediator(m Mediator) { c.mediator = m }

func (c *EditorClient) Receive(e Event) {
	c.inbox = append(c.inbox, e)
	fmt.Printf("    [%s] received %-10s <- %s: %q\n", c.id, e.Kind, e.SenderID, e.Payload)
}

// Convenience methods — they all route through the mediator.
func (c *EditorClient) EditSection(section string) {
	fmt.Printf("  [%s] editing section %q\n", c.id, section)
	c.mediator.Send(Event{Kind: EventEdit, SenderID: c.id, Payload: section})
}

func (c *EditorClient) MoveCursor(pos string) {
	c.mediator.Send(Event{Kind: EventCursor, SenderID: c.id, Payload: pos})
}

func (c *EditorClient) AcquireLock(section string) {
	fmt.Printf("  [%s] acquiring lock on %q\n", c.id, section)
	c.mediator.Send(Event{Kind: EventLock, SenderID: c.id, Payload: "acquire:" + section})
}

func (c *EditorClient) ReleaseLock(section string) {
	fmt.Printf("  [%s] releasing lock on %q\n", c.id, section)
	c.mediator.Send(Event{Kind: EventLock, SenderID: c.id, Payload: "release:" + section})
}

func (c *EditorClient) AddComment(text string) {
	c.mediator.Send(Event{Kind: EventComment, SenderID: c.id, Payload: text})
}

// ---------- BotClient — a read-only observer colleague ----------

// BotClient auto-saves a snapshot whenever an edit is received.
type BotClient struct {
	id       string
	mediator Mediator
	saves    int
}

func NewBotClient(id string) *BotClient { return &BotClient{id: id} }

func (b *BotClient) ID() string             { return b.id }
func (b *BotClient) SetMediator(m Mediator) { b.mediator = m }

func (b *BotClient) Receive(e Event) {
	if e.Kind == EventEdit {
		b.saves++
		fmt.Printf("    [%s] auto-save #%d triggered by edit from %s\n", b.id, b.saves, e.SenderID)
	}
}

// ---------- main ----------

func main() {
	fmt.Println("=== Mediator Pattern: Collaborative Document Hub ===\n")

	hub := NewHub()
	alice := NewEditorClient("alice")
	bob := NewEditorClient("bob")
	carol := NewEditorClient("carol")
	bot := NewBotClient("autosave-bot")

	fmt.Println("--- Registering participants ---")
	hub.Register(alice)
	hub.Register(bob)
	hub.Register(carol)
	hub.Register(bot)

	fmt.Println("\n--- Cursor moves (broadcast to all others) ---")
	alice.MoveCursor("line:42")
	bob.MoveCursor("line:15")

	fmt.Println("\n--- Alice acquires lock on 'introduction' ---")
	alice.AcquireLock("introduction")

	fmt.Println("\n--- Bob tries to edit locked section ---")
	bob.EditSection("introduction")

	fmt.Println("\n--- Alice edits locked section (allowed) ---")
	alice.EditSection("introduction")

	fmt.Println("\n--- Carol adds a comment ---")
	carol.AddComment("This section needs more detail")

	fmt.Println("\n--- Alice releases lock ---")
	alice.ReleaseLock("introduction")

	fmt.Println("\n--- Bob can now edit ---")
	bob.EditSection("introduction")

	hub.Summary()
}
