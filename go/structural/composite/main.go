package main

import (
	"fmt"
	"strings"
)

// Composite Pattern
// Scenario: Virtual file system for a cloud storage service
// Problem: Files and directories should be treated uniformly. Operations like
// Size(), Search(), and Delete() should work on individual files and entire
// directory trees without the caller caring which they have.
//
// Go approach: Go has no abstract classes, so the Component is an interface.
// Both File (leaf) and Directory (composite) implement it. The Directory
// holds a slice of Component — enabling recursive tree structures naturally.
// Methods like Size() and Search() recurse through the tree.

// ---------- Component interface ----------

// FSNode is the uniform interface for both files and directories.
type FSNode interface {
	Name() string
	Size() int64  // bytes; directories return sum of children
	Path() string // full path from root
	IsDir() bool
	Print(indent int) // pretty-print the tree
}

// ---------- Leaf: File ----------

// File is a leaf node — it has no children.
type File struct {
	name     string
	parentPath string
	size     int64
	mimeType string
}

func NewFile(name, parentPath, mimeType string, size int64) *File {
	return &File{name: name, parentPath: parentPath, size: size, mimeType: mimeType}
}

func (f *File) Name() string  { return f.name }
func (f *File) Size() int64   { return f.size }
func (f *File) IsDir() bool   { return false }
func (f *File) Path() string  {
	if f.parentPath == "" {
		return f.name
	}
	return f.parentPath + "/" + f.name
}

func (f *File) Print(indent int) {
	fmt.Printf("%s- %s (%s, %s)\n",
		strings.Repeat("  ", indent), f.name, humanSize(f.size), f.mimeType)
}

// ---------- Composite: Directory ----------

// Directory is a composite node — it contains other FSNode instances.
type Directory struct {
	name     string
	parentPath string
	children []FSNode
}

func NewDirectory(name, parentPath string) *Directory {
	return &Directory{name: name, parentPath: parentPath}
}

func (d *Directory) Name() string { return d.name }
func (d *Directory) IsDir() bool  { return true }
func (d *Directory) Path() string {
	if d.parentPath == "" {
		return d.name
	}
	return d.parentPath + "/" + d.name
}

// Size recurses over all children — this is the composite's core power.
// The caller doesn't know or care whether it's calling Size() on a file or tree.
func (d *Directory) Size() int64 {
	var total int64
	for _, child := range d.children {
		total += child.Size()
	}
	return total
}

// Add appends a child node. The child's parent path is set automatically.
func (d *Directory) Add(node FSNode) *Directory {
	d.children = append(d.children, node)
	return d
}

// Print recursively pretty-prints the directory tree.
func (d *Directory) Print(indent int) {
	fmt.Printf("%s+ %s/ (%s, %d items)\n",
		strings.Repeat("  ", indent), d.name, humanSize(d.Size()), len(d.children))
	for _, child := range d.children {
		child.Print(indent + 1)
	}
}

// Find searches for nodes matching a predicate, recursively.
func (d *Directory) Find(predicate func(FSNode) bool) []FSNode {
	var results []FSNode
	for _, child := range d.children {
		if predicate(child) {
			results = append(results, child)
		}
		// Recurse into sub-directories.
		if sub, ok := child.(*Directory); ok {
			results = append(results, sub.Find(predicate)...)
		}
	}
	return results
}

// Walk calls fn for every node in the tree (depth-first).
func (d *Directory) Walk(fn func(FSNode)) {
	for _, child := range d.children {
		fn(child)
		if sub, ok := child.(*Directory); ok {
			sub.Walk(fn)
		}
	}
}

// ---------- Operations that work on any FSNode (uniform treatment) ----------

// TotalSize returns the total size of any FSNode (file or tree).
// This demonstrates how client code treats files and directories uniformly.
func TotalSize(node FSNode) string {
	return fmt.Sprintf("%s total size: %s", node.Path(), humanSize(node.Size()))
}

// CountFiles counts leaf files under any FSNode.
func CountFiles(node FSNode) int {
	if !node.IsDir() {
		return 1
	}
	dir := node.(*Directory)
	count := 0
	dir.Walk(func(n FSNode) {
		if !n.IsDir() {
			count++
		}
	})
	return count
}

func humanSize(bytes int64) string {
	switch {
	case bytes >= 1<<30:
		return fmt.Sprintf("%.1f GB", float64(bytes)/float64(1<<30))
	case bytes >= 1<<20:
		return fmt.Sprintf("%.1f MB", float64(bytes)/float64(1<<20))
	case bytes >= 1<<10:
		return fmt.Sprintf("%.1f KB", float64(bytes)/float64(1<<10))
	default:
		return fmt.Sprintf("%d B", bytes)
	}
}

func main() {
	// Build a realistic file system tree.
	root := NewDirectory("my-project", "")

	// src/
	src := NewDirectory("src", root.Path())
	src.Add(NewFile("main.go", src.Path(), "text/x-go", 4_096))
	src.Add(NewFile("config.go", src.Path(), "text/x-go", 2_048))

	handlers := NewDirectory("handlers", src.Path())
	handlers.Add(NewFile("auth.go", handlers.Path(), "text/x-go", 8_192))
	handlers.Add(NewFile("users.go", handlers.Path(), "text/x-go", 12_288))
	handlers.Add(NewFile("orders.go", handlers.Path(), "text/x-go", 15_360))
	src.Add(handlers)

	models := NewDirectory("models", src.Path())
	models.Add(NewFile("user.go", models.Path(), "text/x-go", 3_072))
	models.Add(NewFile("order.go", models.Path(), "text/x-go", 5_120))
	src.Add(models)
	root.Add(src)

	// docs/
	docs := NewDirectory("docs", root.Path())
	docs.Add(NewFile("README.md", docs.Path(), "text/markdown", 20_480))
	docs.Add(NewFile("API.md", docs.Path(), "text/markdown", 51_200))

	diagrams := NewDirectory("diagrams", docs.Path())
	diagrams.Add(NewFile("architecture.png", diagrams.Path(), "image/png", 512_000))
	diagrams.Add(NewFile("er-diagram.svg", diagrams.Path(), "image/svg+xml", 24_576))
	docs.Add(diagrams)
	root.Add(docs)

	// dist/
	dist := NewDirectory("dist", root.Path())
	dist.Add(NewFile("app-linux-amd64", dist.Path(), "application/octet-stream", 8_388_608))
	dist.Add(NewFile("app-darwin-arm64", dist.Path(), "application/octet-stream", 7_340_032))
	root.Add(dist)

	// ---------- Uniform operations — same call on leaf or tree ----------
	fmt.Println("=== File System Tree ===")
	root.Print(0)

	fmt.Println("\n=== Size (same call on file or directory) ===")
	// Works on a single file...
	var anyNode FSNode = handlers.children[0]
	fmt.Println(TotalSize(anyNode))
	// ...and on a whole subtree.
	fmt.Println(TotalSize(src))
	fmt.Println(TotalSize(root))

	fmt.Println("\n=== File counts ===")
	fmt.Printf("src/: %d files\n", CountFiles(src))
	fmt.Printf("docs/: %d files\n", CountFiles(docs))
	fmt.Printf("total: %d files\n", CountFiles(root))

	// ---------- Search: find all Go source files larger than 5 KB ----------
	fmt.Println("\n=== Search: Go files > 5 KB ===")
	large := root.Find(func(n FSNode) bool {
		f, ok := n.(*File)
		return ok && strings.HasSuffix(f.name, ".go") && f.size > 5_120
	})
	for _, f := range large {
		fmt.Printf("  %s (%s)\n", f.Path(), humanSize(f.Size()))
	}

	// ---------- Search: all images ----------
	fmt.Println("\n=== Search: image files ===")
	images := root.Find(func(n FSNode) bool {
		f, ok := n.(*File)
		return ok && strings.HasPrefix(f.mimeType, "image/")
	})
	for _, img := range images {
		fmt.Printf("  %s\n", img.Path())
	}
}
