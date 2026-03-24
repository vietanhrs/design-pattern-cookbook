/**
 * Iterator Pattern — Paginated API Results & Custom Collections
 *
 * Problem: Clients need to traverse different collection types (paginated
 * API results, tree structures, filtered datasets) without knowing their
 * internal structure. The traversal logic shouldn't be duplicated across
 * the codebase.
 *
 * Solution: Implement the Iterator protocol. TypeScript's built-in
 * Symbol.iterator and generator functions make this idiomatic.
 */

// ── TypeScript built-in Iterator types ───────────────────────────────────────
// Iterator<T>, Iterable<T>, IterableIterator<T> are already defined in lib.es2015

// ── Example 1: Paginated API iterator ────────────────────────────────────────

interface Page<T> {
  items: T[];
  nextCursor?: string;
  totalCount: number;
}

interface Product {
  id: string;
  name: string;
  price: number;
  category: string;
}

// Simulates an HTTP API that returns paginated results
async function fetchProductsPage(cursor?: string, pageSize = 5): Promise<Page<Product>> {
  const allProducts: Product[] = Array.from({ length: 23 }, (_, i) => ({
    id: `prod_${String(i + 1).padStart(3, "0")}`,
    name: `Product ${i + 1}`,
    price: Math.round(Math.random() * 10000) / 100,
    category: ["electronics", "clothing", "food", "books"][i % 4],
  }));

  const startIndex = cursor ? parseInt(cursor) : 0;
  const items = allProducts.slice(startIndex, startIndex + pageSize);
  const nextIndex = startIndex + pageSize;

  return {
    items,
    nextCursor: nextIndex < allProducts.length ? String(nextIndex) : undefined,
    totalCount: allProducts.length,
  };
}

// Async generator that transparently handles pagination
async function* paginatedProducts(pageSize = 5): AsyncGenerator<Product> {
  let cursor: string | undefined;
  let pageNum = 0;

  do {
    pageNum++;
    const page = await fetchProductsPage(cursor, pageSize);
    console.log(`  [Paginator] Fetched page ${pageNum}: ${page.items.length} items (total: ${page.totalCount})`);

    for (const item of page.items) {
      yield item;
    }

    cursor = page.nextCursor;
  } while (cursor);
}

// ── Example 2: Binary Search Tree with multiple traversal strategies ──────────

class BSTNode<T> {
  left: BSTNode<T> | null = null;
  right: BSTNode<T> | null = null;

  constructor(
    public value: T,
    public key: number
  ) {}
}

class BinarySearchTree<T> implements Iterable<T> {
  private root: BSTNode<T> | null = null;
  private size = 0;

  insert(key: number, value: T): void {
    this.root = this.insertNode(this.root, key, value);
    this.size++;
  }

  private insertNode(node: BSTNode<T> | null, key: number, value: T): BSTNode<T> {
    if (!node) return new BSTNode(value, key);
    if (key < node.key) node.left = this.insertNode(node.left, key, value);
    else if (key > node.key) node.right = this.insertNode(node.right, key, value);
    return node;
  }

  // Default iterator: in-order traversal (sorted)
  [Symbol.iterator](): Iterator<T> {
    return this.inOrder();
  }

  // Generator-based in-order traversal: left → root → right
  *inOrder(): IterableIterator<T> {
    yield* this.inOrderTraverse(this.root);
  }

  private *inOrderTraverse(node: BSTNode<T> | null): Generator<T> {
    if (!node) return;
    yield* this.inOrderTraverse(node.left);
    yield node.value;
    yield* this.inOrderTraverse(node.right);
  }

  // Pre-order: root → left → right (useful for serialization)
  *preOrder(): IterableIterator<T> {
    yield* this.preOrderTraverse(this.root);
  }

  private *preOrderTraverse(node: BSTNode<T> | null): Generator<T> {
    if (!node) return;
    yield node.value;
    yield* this.preOrderTraverse(node.left);
    yield* this.preOrderTraverse(node.right);
  }

  // Level-order (BFS): useful for printing the tree shape
  *levelOrder(): IterableIterator<T> {
    if (!this.root) return;
    const queue: BSTNode<T>[] = [this.root];
    while (queue.length > 0) {
      const node = queue.shift()!;
      yield node.value;
      if (node.left) queue.push(node.left);
      if (node.right) queue.push(node.right);
    }
  }

  getSize(): number {
    return this.size;
  }
}

// ── Example 3: Lazy range iterator (like Python's range()) ───────────────────

function* range(start: number, end: number, step = 1): Generator<number> {
  for (let i = start; step > 0 ? i < end : i > end; i += step) {
    yield i;
  }
}

// ── Example 4: Filtering / mapping iterators (lazy pipeline) ─────────────────

function* filter<T>(iterable: Iterable<T>, predicate: (item: T) => boolean): Generator<T> {
  for (const item of iterable) {
    if (predicate(item)) yield item;
  }
}

function* map<T, U>(iterable: Iterable<T>, transform: (item: T) => U): Generator<U> {
  for (const item of iterable) {
    yield transform(item);
  }
}

function* take<T>(iterable: Iterable<T>, n: number): Generator<T> {
  let count = 0;
  for (const item of iterable) {
    if (count >= n) return;
    yield item;
    count++;
  }
}

function collect<T>(iterable: Iterable<T>): T[] {
  return [...iterable];
}

// ── Example 5: Bidirectional iterator for a playlist ─────────────────────────

class Playlist {
  private tracks: string[];
  private currentIndex = 0;

  constructor(tracks: string[]) {
    this.tracks = tracks;
  }

  // Forward iterator (implements Iterable<string>)
  [Symbol.iterator](): Iterator<string> {
    let index = 0;
    const tracks = this.tracks;
    return {
      next(): IteratorResult<string> {
        if (index < tracks.length) {
          return { value: tracks[index++], done: false };
        }
        return { value: undefined as unknown as string, done: true };
      },
    };
  }

  // Reverse iterator
  *reversed(): IterableIterator<string> {
    for (let i = this.tracks.length - 1; i >= 0; i--) {
      yield this.tracks[i];
    }
  }

  // Circular iterator — never ends, wraps around
  *circular(): IterableIterator<string> {
    while (true) {
      yield this.tracks[this.currentIndex];
      this.currentIndex = (this.currentIndex + 1) % this.tracks.length;
    }
  }

  getCurrent(): string {
    return this.tracks[this.currentIndex];
  }
}

// ── Demo ─────────────────────────────────────────────────────────────────────

async function main() {
  console.log("=== Paginated API Iterator ===");
  let count = 0;
  let totalPrice = 0;
  for await (const product of paginatedProducts(7)) {
    totalPrice += product.price;
    count++;
  }
  console.log(`Iterated ${count} products, avg price: $${(totalPrice / count).toFixed(2)}\n`);

  console.log("=== BST Traversals ===");
  const bst = new BinarySearchTree<string>();
  const entries = [
    [5, "five"], [3, "three"], [7, "seven"], [1, "one"],
    [4, "four"], [6, "six"], [9, "nine"],
  ] as const;
  entries.forEach(([k, v]) => bst.insert(k, v));

  console.log("In-order (sorted):", collect(bst.inOrder()).join(", "));
  console.log("Pre-order:        ", collect(bst.preOrder()).join(", "));
  console.log("Level-order (BFS):", collect(bst.levelOrder()).join(", "));
  // Default iterator via spread
  console.log("Default [...bst]: ", [...bst].join(", "));

  console.log("\n=== Lazy Range & Pipeline ===");
  // Even squares from 1–30 that are > 100 — evaluated lazily
  const result = collect(
    take(
      filter(
        map(range(1, 30), (n) => n * n),
        (n) => n % 2 === 0 && n > 100
      ),
      5
    )
  );
  console.log("Even squares > 100 (first 5):", result);

  console.log("\n=== Playlist Iterator ===");
  const playlist = new Playlist(["Bohemian Rhapsody", "Hotel California", "Stairway to Heaven", "Imagine"]);
  console.log("Forward:", [...playlist].join(" → "));
  console.log("Reversed:", collect(playlist.reversed()).join(" → "));

  // Circular: play 7 tracks from a 4-track playlist
  const circularGen = playlist.circular();
  const circularPlay = Array.from({ length: 7 }, () => circularGen.next().value as string);
  console.log("Circular (7 plays):", circularPlay.join(" → "));
}

main().catch(console.error);
