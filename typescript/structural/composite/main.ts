/**
 * Composite Pattern — File System
 *
 * Problem: A file system contains files and directories. Directories can
 * contain both files and other directories. Client code needs to operate
 * uniformly on individual files and complex directory trees (e.g., calculate
 * total size, list all paths, search by name).
 *
 * Solution: Define a common `FileSystemNode` interface for both leaf (File)
 * and composite (Directory) objects. The composite stores children and
 * delegates operations recursively.
 */

// ── Component interface ───────────────────────────────────────────────────────

interface FileSystemNode {
  readonly name: string;
  readonly createdAt: Date;
  getSize(): number;                          // bytes
  getPath(): string;
  search(query: string): FileSystemNode[];
  print(indent?: number): void;
  toJSON(): object;
}

// ── Leaf ─────────────────────────────────────────────────────────────────────

class File implements FileSystemNode {
  readonly createdAt = new Date();

  constructor(
    readonly name: string,
    private readonly content: string,
    private parent: Directory | null = null
  ) {}

  setParent(parent: Directory): void {
    this.parent = parent;
  }

  getSize(): number {
    return Buffer.byteLength(this.content, "utf8");
  }

  getPath(): string {
    return this.parent ? `${this.parent.getPath()}/${this.name}` : `/${this.name}`;
  }

  search(query: string): FileSystemNode[] {
    return this.name.toLowerCase().includes(query.toLowerCase()) ? [this] : [];
  }

  getContent(): string {
    return this.content;
  }

  print(indent = 0): void {
    const spaces = " ".repeat(indent);
    console.log(`${spaces}📄 ${this.name} (${this.getSize()} B)`);
  }

  toJSON(): object {
    return { type: "file", name: this.name, size: this.getSize(), path: this.getPath() };
  }
}

// ── Composite ─────────────────────────────────────────────────────────────────

class Directory implements FileSystemNode {
  readonly createdAt = new Date();
  private children: FileSystemNode[] = [];
  private parent: Directory | null = null;

  constructor(readonly name: string) {}

  setParent(parent: Directory): void {
    this.parent = parent;
  }

  getPath(): string {
    if (!this.parent) return `/${this.name}`;
    return `${this.parent.getPath()}/${this.name}`;
  }

  // Add a child and wire up the parent reference
  add(node: FileSystemNode): this {
    if (node instanceof File) {
      node.setParent(this);
    } else if (node instanceof Directory) {
      node.setParent(this);
    }
    this.children.push(node);
    return this;
  }

  remove(name: string): boolean {
    const idx = this.children.findIndex((c) => c.name === name);
    if (idx === -1) return false;
    this.children.splice(idx, 1);
    return true;
  }

  getChildren(): readonly FileSystemNode[] {
    return this.children;
  }

  // Recursive size: sum of all children
  getSize(): number {
    return this.children.reduce((sum, child) => sum + child.getSize(), 0);
  }

  // Recursive search through the whole subtree
  search(query: string): FileSystemNode[] {
    const results: FileSystemNode[] = [];
    if (this.name.toLowerCase().includes(query.toLowerCase())) {
      results.push(this);
    }
    for (const child of this.children) {
      results.push(...child.search(query));
    }
    return results;
  }

  print(indent = 0): void {
    const spaces = " ".repeat(indent);
    const sizeKb = (this.getSize() / 1024).toFixed(1);
    console.log(`${spaces}📁 ${this.name}/ (${sizeKb} KB)`);
    for (const child of this.children) {
      child.print(indent + 2);
    }
  }

  // Count files recursively
  countFiles(): number {
    return this.children.reduce((count, child) => {
      if (child instanceof File) return count + 1;
      if (child instanceof Directory) return count + child.countFiles();
      return count;
    }, 0);
  }

  // Flatten all file paths in the subtree
  getAllFilePaths(): string[] {
    const paths: string[] = [];
    for (const child of this.children) {
      if (child instanceof File) {
        paths.push(child.getPath());
      } else if (child instanceof Directory) {
        paths.push(...child.getAllFilePaths());
      }
    }
    return paths;
  }

  toJSON(): object {
    return {
      type: "directory",
      name: this.name,
      path: this.getPath(),
      size: this.getSize(),
      children: this.children.map((c) => c.toJSON()),
    };
  }
}

// ── Utility: file size formatter ─────────────────────────────────────────────

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

// ── Demo ─────────────────────────────────────────────────────────────────────

function main() {
  // Build a realistic project directory structure
  const root = new Directory("my-project");

  const src = new Directory("src");
  const components = new Directory("components");
  const utils = new Directory("utils");
  const tests = new Directory("tests");
  const docs = new Directory("docs");

  // Source files
  components.add(new File("Button.tsx", `import React from 'react';\nexport const Button = ({ children, onClick }) => (\n  <button onClick={onClick} className="btn">{children}</button>\n);`));
  components.add(new File("Modal.tsx", `import React, { useState } from 'react';\nexport const Modal = ({ title, content }) => {\n  const [open, setOpen] = useState(false);\n  return open ? <div className="modal">{content}</div> : null;\n};`));
  components.add(new File("DataTable.tsx", "x".repeat(4096))); // 4 KB file

  utils.add(new File("auth.ts", `export const verifyToken = (token: string) => jwt.verify(token, process.env.JWT_SECRET);\nexport const hashPassword = async (pw: string) => bcrypt.hash(pw, 12);`));
  utils.add(new File("validators.ts", `export const isEmail = (s: string) => /^[^@]+@[^@]+$/.test(s);\nexport const isUUID = (s: string) => /^[0-9a-f-]{36}$/i.test(s);`));
  utils.add(new File("logger.ts", `import pino from 'pino';\nexport const logger = pino({ level: process.env.LOG_LEVEL ?? 'info' });`));

  src.add(new File("index.ts", "export * from './components';\nexport * from './utils';"));
  src.add(new File("app.ts", `import express from 'express';\nconst app = express();\napp.listen(3000);`));
  src.add(components);
  src.add(utils);

  // Tests
  tests.add(new File("Button.test.tsx", "test('renders button', () => { render(<Button>Click</Button>); });"));
  tests.add(new File("auth.test.ts", "test('verifyToken throws on invalid', () => { expect(() => verifyToken('bad')).toThrow(); });"));

  // Docs
  docs.add(new File("README.md", "# My Project\n\n## Installation\n```\nnpm install\n```\n\n## Usage\nSee the [API docs](./api.md).\n"));
  docs.add(new File("api.md", "## API Reference\n\n### POST /auth/login\nReturns a JWT token.\n"));

  // Config files at root
  root.add(src);
  root.add(tests);
  root.add(docs);
  root.add(new File("package.json", '{"name":"my-project","version":"1.0.0","scripts":{"build":"tsc","test":"jest"}}'));
  root.add(new File("tsconfig.json", '{"compilerOptions":{"target":"ES2020","strict":true}}'));
  root.add(new File(".gitignore", "node_modules/\ndist/\n.env\n"));

  // ── Tree display ─────────────────────────────────────────────────────────────
  console.log("=== Project Structure ===");
  root.print();

  // ── Aggregate operations ─────────────────────────────────────────────────────
  console.log("\n=== Statistics ===");
  console.log(`Total size: ${formatSize(root.getSize())}`);
  console.log(`Total files: ${root.countFiles()}`);

  // ── Search ───────────────────────────────────────────────────────────────────
  console.log("\n=== Search: 'auth' ===");
  const authResults = root.search("auth");
  authResults.forEach((node) => console.log(`  ${node.getPath()}`));

  console.log("\n=== Search: 'test' ===");
  const testResults = root.search("test");
  testResults.forEach((node) => console.log(`  ${node.getPath()}`));

  // ── All file paths ───────────────────────────────────────────────────────────
  console.log("\n=== All file paths ===");
  root.getAllFilePaths().forEach((p) => console.log(`  ${p}`));

  // ── Demonstrate uniform interface ────────────────────────────────────────────
  console.log("\n=== Uniform interface: size of individual nodes ===");
  const nodes: FileSystemNode[] = [src, components, docs];
  for (const node of nodes) {
    // Same getSize() call works whether it's a file or directory
    console.log(`  ${node.name}: ${formatSize(node.getSize())}`);
  }
}

main();
