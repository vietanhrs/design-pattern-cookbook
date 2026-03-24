package main

import (
	"fmt"
	"sort"
	"strings"
)

// Iterator Pattern
// Scenario: A data pipeline with multiple collection types (in-memory slice,
// paginated API cursor, filtered view) that all need to be processed by the
// same pipeline stages — deduplication, transformation, and aggregation.
//
// Problem: Pipeline stages should not care whether data comes from a local slice,
// a database cursor, or a remote paginated endpoint. Switching collection types
// should not require rewriting pipeline logic.
//
// Go approach: Go's range-based for loop cannot be extended, so the canonical
// idiomatic iterator is a channel or a Next()/Value() pair. We show both:
// 1. The Iterator[T] interface (Next bool, Value()) — explicit pull iteration.
// 2. The channel-based iterator (func() <-chan T) — push iteration via goroutines.
// Both are used with the same pipeline functions to show interoperability.

// ---------- Generic Iterator interface ----------

// Iterator[T] is the canonical pull iterator.
// HasNext reports whether more items are available; Value returns the current item.
// Calling Value before Next is called at least once is undefined.
type Iterator[T any] interface {
	Next() bool
	Value() T
}

// Collect drains an iterator into a slice.
func Collect[T any](it Iterator[T]) []T {
	var result []T
	for it.Next() {
		result = append(result, it.Value())
	}
	return result
}

// Filter returns a new iterator that only yields items matching pred.
func Filter[T any](it Iterator[T], pred func(T) bool) Iterator[T] {
	return &filterIter[T]{inner: it, pred: pred}
}

type filterIter[T any] struct {
	inner   Iterator[T]
	pred    func(T) bool
	current T
	valid   bool
}

func (f *filterIter[T]) Next() bool {
	for f.inner.Next() {
		if f.pred(f.inner.Value()) {
			f.current = f.inner.Value()
			f.valid = true
			return true
		}
	}
	f.valid = false
	return false
}

func (f *filterIter[T]) Value() T { return f.current }

// Map transforms each item. Since Go generics don't allow method-level type params,
// we use a package-level function.
func Map[T, U any](it Iterator[T], fn func(T) U) Iterator[U] {
	return &mapIter[T, U]{inner: it, fn: fn}
}

type mapIter[T, U any] struct {
	inner   Iterator[T]
	fn      func(T) U
	current U
}

func (m *mapIter[T, U]) Next() bool {
	if m.inner.Next() {
		m.current = m.fn(m.inner.Value())
		return true
	}
	return false
}

func (m *mapIter[T, U]) Value() U { return m.current }

// ---------- Concrete Iterators ----------

// SliceIterator iterates over an in-memory slice.
type SliceIterator[T any] struct {
	data    []T
	pos     int
	current T
}

func NewSliceIterator[T any](data []T) *SliceIterator[T] {
	return &SliceIterator[T]{data: data, pos: -1}
}

func (s *SliceIterator[T]) Next() bool {
	s.pos++
	if s.pos < len(s.data) {
		s.current = s.data[s.pos]
		return true
	}
	return false
}

func (s *SliceIterator[T]) Value() T { return s.current }

// RangeIterator yields integers in [start, end).
type RangeIterator struct {
	current, end, step int
}

func NewRangeIterator(start, end, step int) *RangeIterator {
	return &RangeIterator{current: start - step, end: end, step: step}
}

func (r *RangeIterator) Next() bool {
	r.current += r.step
	return r.current < r.end
}

func (r *RangeIterator) Value() int { return r.current }

// PaginatedIterator simulates a cursor over paginated data (e.g., a DB or REST API).
type PaginatedIterator[T any] struct {
	fetchPage   func(page int) []T // simulates a page fetch
	pageSize    int
	page        int
	buffer      []T
	bufPos      int
	current     T
	exhausted   bool
}

func NewPaginatedIterator[T any](pageSize int, fetchPage func(page int) []T) *PaginatedIterator[T] {
	return &PaginatedIterator[T]{fetchPage: fetchPage, pageSize: pageSize}
}

func (p *PaginatedIterator[T]) Next() bool {
	if p.exhausted {
		return false
	}
	if p.bufPos >= len(p.buffer) {
		p.buffer = p.fetchPage(p.page)
		p.page++
		p.bufPos = 0
		if len(p.buffer) == 0 {
			p.exhausted = true
			return false
		}
	}
	p.current = p.buffer[p.bufPos]
	p.bufPos++
	return true
}

func (p *PaginatedIterator[T]) Value() T { return p.current }

// ---------- Channel-based (push) iterator ----------

// ChanIterator wraps a channel as an Iterator[T].
type ChanIterator[T any] struct {
	ch      <-chan T
	current T
}

func NewChanIterator[T any](ch <-chan T) *ChanIterator[T] {
	return &ChanIterator[T]{ch: ch}
}

func (c *ChanIterator[T]) Next() bool {
	v, ok := <-c.ch
	if ok {
		c.current = v
	}
	return ok
}

func (c *ChanIterator[T]) Value() T { return c.current }

// SortedMerge merges two sorted iterators into one sorted stream via a channel.
func SortedMerge(a, b Iterator[int]) <-chan int {
	ch := make(chan int)
	go func() {
		defer close(ch)
		aOK := a.Next()
		bOK := b.Next()
		for aOK || bOK {
			switch {
			case aOK && (!bOK || a.Value() <= b.Value()):
				ch <- a.Value()
				aOK = a.Next()
			default:
				ch <- b.Value()
				bOK = b.Next()
			}
		}
	}()
	return ch
}

// ---------- Domain: Log entries ----------

type LogEntry struct {
	Level   string
	Message string
	Service string
}

func (l LogEntry) String() string {
	return fmt.Sprintf("[%s] %s: %s", l.Level, l.Service, l.Message)
}

// ---------- main ----------

func main() {
	fmt.Println("=== Iterator Pattern: Multi-Source Data Pipeline ===\n")

	// 1. Slice iterator with filter + map
	fmt.Println("--- 1. Slice iterator with filter + map ---")
	logs := []LogEntry{
		{"ERROR", "connection refused", "auth"},
		{"INFO", "user logged in", "auth"},
		{"ERROR", "disk full", "storage"},
		{"WARN", "high memory", "worker"},
		{"ERROR", "timeout", "gateway"},
		{"INFO", "request OK", "gateway"},
	}
	sliceIt := NewSliceIterator(logs)
	errOnly := Filter[LogEntry](sliceIt, func(e LogEntry) bool { return e.Level == "ERROR" })
	messages := Map[LogEntry, string](errOnly, func(e LogEntry) string { return e.String() })
	fmt.Println("  Errors only:")
	for messages.Next() {
		fmt.Printf("    %s\n", messages.Value())
	}

	// 2. Range iterator
	fmt.Println("\n--- 2. Range iterator (even numbers 0..20) ---")
	ri := NewRangeIterator(0, 20, 2)
	var evens []string
	for ri.Next() {
		evens = append(evens, fmt.Sprint(ri.Value()))
	}
	fmt.Printf("  %s\n", strings.Join(evens, ", "))

	// 3. Paginated iterator simulating a remote API
	fmt.Println("\n--- 3. Paginated iterator (3 items/page, 7 total) ---")
	allItems := []string{"alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta"}
	pageIt := NewPaginatedIterator(3, func(page int) []string {
		start := page * 3
		if start >= len(allItems) {
			return nil
		}
		end := start + 3
		if end > len(allItems) {
			end = len(allItems)
		}
		fmt.Printf("  [fetch page %d]\n", page)
		return allItems[start:end]
	})
	items := Collect(pageIt)
	fmt.Printf("  collected: %v\n", items)

	// 4. Channel-based sorted merge
	fmt.Println("\n--- 4. Sorted merge of two sorted iterators ---")
	a := NewSliceIterator([]int{1, 3, 5, 7, 9})
	b := NewSliceIterator([]int{2, 4, 6, 8, 10})
	merged := SortedMerge(a, b)
	chanIt := NewChanIterator(merged)
	var mergedNums []string
	for chanIt.Next() {
		mergedNums = append(mergedNums, fmt.Sprint(chanIt.Value()))
	}
	fmt.Printf("  merged: %s\n", strings.Join(mergedNums, ", "))

	// 5. Pipeline: aggregate error counts per service
	fmt.Println("\n--- 5. Aggregate errors per service ---")
	counts := map[string]int{}
	it2 := Filter[LogEntry](NewSliceIterator(logs), func(e LogEntry) bool { return e.Level == "ERROR" })
	for it2.Next() {
		counts[it2.Value().Service]++
	}
	type kv struct{ k string; v int }
	var sorted []kv
	for k, v := range counts {
		sorted = append(sorted, kv{k, v})
	}
	sort.Slice(sorted, func(i, j int) bool { return sorted[i].k < sorted[j].k })
	for _, pair := range sorted {
		fmt.Printf("  %s: %d error(s)\n", pair.k, pair.v)
	}
}
