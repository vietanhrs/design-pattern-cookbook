"""
Iterator Pattern — Custom Iterators & Tree Traversal
=====================================================
Intent: Provide a way to access elements of an aggregate object sequentially
without exposing its underlying representation.

Real-world scenario: Two scenarios —
1. A paginated REST API cursor that lazily fetches pages of results, presenting
   them as a flat iterable to callers (hides pagination mechanics).
2. A binary search tree that supports multiple traversal strategies (in-order,
   pre-order, level-order) selectable at call time.

Pythonic notes:
- Python's iterator protocol: __iter__ returning self, __next__ raising StopIteration
- Generator functions (yield) are the idiomatic way to write iterators in Python
- The built-in iter() / next() work with any object implementing the protocol
- itertools provides composable building blocks (islice, chain, takewhile, etc.)
- typing.Iterator and typing.Generator for type annotations
- Python's for-loop, list comprehensions, and unpacking all use the iterator protocol
"""
from __future__ import annotations

import itertools
from collections import deque
from dataclasses import dataclass, field
from typing import Generic, Iterator, TypeVar

T = TypeVar("T")


# ===========================================================================
# Part 1: Paginated API Iterator
# ===========================================================================

@dataclass
class Page:
    items: list[dict]
    next_cursor: str | None  # None means last page


class FakeProductAPI:
    """Simulates a REST API with cursor-based pagination."""

    _DATA: list[dict] = [
        {"id": i, "name": f"Product {i}", "price": round(9.99 + i * 3.5, 2)}
        for i in range(1, 26)  # 25 products total
    ]

    def fetch(self, cursor: str | None = None, page_size: int = 5) -> Page:
        """Return one page of results given an opaque cursor."""
        start = int(cursor) if cursor else 0
        end = start + page_size
        items = self._DATA[start:end]
        next_cursor = str(end) if end < len(self._DATA) else None
        return Page(items=items, next_cursor=next_cursor)


class PaginatedIterator:
    """Iterator that transparently walks all pages of a paginated API.

    Usage:
        for product in PaginatedIterator(api, page_size=5):
            process(product)

    No caller code needs to know about pages or cursors.
    """

    def __init__(self, api: FakeProductAPI, page_size: int = 5) -> None:
        self._api = api
        self._page_size = page_size
        self._buffer: list[dict] = []
        self._cursor: str | None = None
        self._exhausted = False
        self._pages_fetched = 0

    def __iter__(self) -> Iterator[dict]:
        return self

    def __next__(self) -> dict:
        # Refill buffer from the next page when empty
        while not self._buffer:
            if self._exhausted:
                raise StopIteration
            page = self._api.fetch(self._cursor, self._page_size)
            self._pages_fetched += 1
            self._buffer = list(reversed(page.items))  # reverse so we pop from end
            if page.next_cursor is None:
                self._exhausted = True
            else:
                self._cursor = page.next_cursor
            if not self._buffer:
                raise StopIteration
        return self._buffer.pop()


def paginated_generator(api: FakeProductAPI, page_size: int = 5) -> Iterator[dict]:
    """Generator version — same semantics, less code.

    Generators are the idiomatic Python approach; the class above shows the
    explicit protocol for educational purposes.
    """
    cursor: str | None = None
    while True:
        page = api.fetch(cursor, page_size)
        yield from page.items
        if page.next_cursor is None:
            return
        cursor = page.next_cursor


# ===========================================================================
# Part 2: Binary Search Tree with Pluggable Traversal
# ===========================================================================

@dataclass
class BSTNode(Generic[T]):
    value: T
    left: BSTNode[T] | None = field(default=None, repr=False)
    right: BSTNode[T] | None = field(default=None, repr=False)


class BinarySearchTree(Generic[T]):
    """BST with iterator support for multiple traversal orders."""

    def __init__(self) -> None:
        self._root: BSTNode[T] | None = None
        self._size = 0

    def insert(self, value: T) -> None:
        self._root = self._insert(self._root, value)
        self._size += 1

    def _insert(self, node: BSTNode[T] | None, value: T) -> BSTNode[T]:
        if node is None:
            return BSTNode(value)
        if value < node.value:      # type: ignore[operator]
            node.left = self._insert(node.left, value)
        elif value > node.value:    # type: ignore[operator]
            node.right = self._insert(node.right, value)
        return node

    def __len__(self) -> int:
        return self._size

    # Default iteration = in-order (sorted for BST)
    def __iter__(self) -> Iterator[T]:
        return self.inorder()

    def inorder(self) -> Iterator[T]:
        """Left -> Root -> Right  (sorted ascending for BST)."""
        def _traverse(node: BSTNode[T] | None) -> Iterator[T]:
            if node is None:
                return
            yield from _traverse(node.left)
            yield node.value
            yield from _traverse(node.right)
        return _traverse(self._root)

    def preorder(self) -> Iterator[T]:
        """Root -> Left -> Right  (useful for tree serialisation)."""
        def _traverse(node: BSTNode[T] | None) -> Iterator[T]:
            if node is None:
                return
            yield node.value
            yield from _traverse(node.left)
            yield from _traverse(node.right)
        return _traverse(self._root)

    def postorder(self) -> Iterator[T]:
        """Left -> Right -> Root  (useful for deletion / expression eval)."""
        def _traverse(node: BSTNode[T] | None) -> Iterator[T]:
            if node is None:
                return
            yield from _traverse(node.left)
            yield from _traverse(node.right)
            yield node.value
        return _traverse(self._root)

    def level_order(self) -> Iterator[T]:
        """Breadth-first level-by-level traversal."""
        if self._root is None:
            return
        queue: deque[BSTNode[T]] = deque([self._root])
        while queue:
            node = queue.popleft()
            yield node.value
            if node.left:  queue.append(node.left)
            if node.right: queue.append(node.right)

    def level_order_grouped(self) -> Iterator[list[T]]:
        """Yields one list per level — useful for visualisation."""
        if self._root is None:
            return
        current_level: list[BSTNode[T]] = [self._root]
        while current_level:
            yield [n.value for n in current_level]
            current_level = [
                child
                for node in current_level
                for child in (node.left, node.right)
                if child is not None
            ]

    def reverse_inorder(self) -> Iterator[T]:
        """Right -> Root -> Left  (sorted descending)."""
        return reversed(list(self.inorder()))

    def range_query(self, low: T, high: T) -> Iterator[T]:
        """Yield only values in [low, high] — prunes branches outside range."""
        def _traverse(node: BSTNode[T] | None) -> Iterator[T]:
            if node is None:
                return
            if node.value > low:    # type: ignore[operator]
                yield from _traverse(node.left)
            if low <= node.value <= high:  # type: ignore[operator]
                yield node.value
            if node.value < high:   # type: ignore[operator]
                yield from _traverse(node.right)
        return _traverse(self._root)


# ===========================================================================
# Demo
# ===========================================================================

if __name__ == "__main__":
    print("=== Iterator Pattern: Paginated API & BST Traversal ===\n")

    # --- Part 1: Paginated API ---
    print("--- Paginated API Iterator ---\n")
    api = FakeProductAPI()

    # Class-based iterator
    it = PaginatedIterator(api, page_size=7)
    all_products = list(it)
    print(f"Class iterator: fetched {len(all_products)} products in {it._pages_fetched} page(s)")

    # Generator version
    gen_products = list(paginated_generator(api, page_size=10))
    print(f"Generator:       fetched {len(gen_products)} products")

    # Use with itertools — take first 8, skip first 3
    first_8 = list(itertools.islice(paginated_generator(api, page_size=5), 8))
    print(f"First 8 products: {[p['name'] for p in first_8]}")

    under_30 = list(
        itertools.takewhile(lambda p: p["price"] < 30.0, paginated_generator(api))
    )
    print(f"Products under $30: {len(under_30)} items (up to '{under_30[-1]['name']}')")

    # --- Part 2: BST Traversal ---
    print("\n--- Binary Search Tree Traversal ---\n")
    bst: BinarySearchTree[int] = BinarySearchTree()
    for v in [50, 30, 70, 20, 40, 60, 80, 10, 25, 35, 45]:
        bst.insert(v)

    print(f"Tree size: {len(bst)} nodes")
    print(f"In-order (sorted):   {list(bst.inorder())}")
    print(f"Pre-order:           {list(bst.preorder())}")
    print(f"Post-order:          {list(bst.postorder())}")
    print(f"Level-order (BFS):   {list(bst.level_order())}")
    print(f"Reverse in-order:    {list(bst.reverse_inorder())}")
    print(f"Range [25, 55]:      {list(bst.range_query(25, 55))}")

    print("\nLevel-by-level view:")
    for depth, level in enumerate(bst.level_order_grouped()):
        print(f"  Depth {depth}: {level}")

    # Default __iter__ is in-order
    print(f"\nfor-loop default (in-order): {[v for v in bst]}")

    # Composing with itertools
    top_3_desc = list(itertools.islice(bst.reverse_inorder(), 3))
    print(f"Top 3 largest values: {top_3_desc}")

    # String BST
    words: BinarySearchTree[str] = BinarySearchTree()
    for w in ["mango", "apple", "pear", "banana", "cherry", "kiwi"]:
        words.insert(w)
    print(f"\nWord BST (in-order alphabetical): {list(words)}")
    print(f"Words in range [b..m]: {list(words.range_query('b', 'm'))}")
