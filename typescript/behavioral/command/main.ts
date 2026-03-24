/**
 * Command Pattern — Text Editor with Undo/Redo
 *
 * Problem: A text editor needs operations (insert, delete, format, replace)
 * that can be undone, redone, and replayed. Operations need to be queued,
 * logged, and potentially sent over the network for collaborative editing.
 *
 * Solution: Encapsulate each operation as a command object with execute()
 * and undo() methods. An invoker (Editor) maintains a history stack.
 * Commands are decoupled from the receiver (Document).
 */

// ── Document (Receiver) ───────────────────────────────────────────────────────

class Document {
  private content: string;
  private version = 0;

  constructor(initialContent = "") {
    this.content = initialContent;
  }

  getContent(): string {
    return this.content;
  }

  getLength(): number {
    return this.content.length;
  }

  getVersion(): number {
    return this.version;
  }

  // Low-level operations the commands call directly
  insertAt(index: number, text: string): void {
    this.content = this.content.slice(0, index) + text + this.content.slice(index);
    this.version++;
  }

  deleteRange(index: number, length: number): string {
    const deleted = this.content.slice(index, index + length);
    this.content = this.content.slice(0, index) + this.content.slice(index + length);
    this.version++;
    return deleted;
  }

  replaceRange(index: number, length: number, replacement: string): string {
    const original = this.content.slice(index, index + length);
    this.content = this.content.slice(0, index) + replacement + this.content.slice(index + length);
    this.version++;
    return original;
  }

  toString(): string {
    return `[v${this.version}] "${this.content}"`;
  }
}

// ── Command interface ─────────────────────────────────────────────────────────

interface Command {
  readonly name: string;
  execute(): void;
  undo(): void;
  // For command logging / collaborative editing
  serialize(): object;
}

// ── Concrete Commands ─────────────────────────────────────────────────────────

class InsertCommand implements Command {
  readonly name = "insert";

  constructor(
    private readonly doc: Document,
    private readonly index: number,
    private readonly text: string
  ) {}

  execute(): void {
    this.doc.insertAt(this.index, this.text);
    console.log(`  [Insert] at ${this.index}: "${this.text}"`);
  }

  undo(): void {
    this.doc.deleteRange(this.index, this.text.length);
    console.log(`  [Undo Insert] removed "${this.text}" at ${this.index}`);
  }

  serialize(): object {
    return { command: this.name, index: this.index, text: this.text };
  }
}

class DeleteCommand implements Command {
  readonly name = "delete";
  private deletedText = "";

  constructor(
    private readonly doc: Document,
    private readonly index: number,
    private readonly length: number
  ) {}

  execute(): void {
    this.deletedText = this.doc.deleteRange(this.index, this.length);
    console.log(`  [Delete] ${this.length} chars at ${this.index}: "${this.deletedText}"`);
  }

  undo(): void {
    // Restore the deleted text at the original position
    this.doc.insertAt(this.index, this.deletedText);
    console.log(`  [Undo Delete] restored "${this.deletedText}" at ${this.index}`);
  }

  serialize(): object {
    return { command: this.name, index: this.index, length: this.length };
  }
}

class ReplaceCommand implements Command {
  readonly name = "replace";
  private originalText = "";

  constructor(
    private readonly doc: Document,
    private readonly index: number,
    private readonly length: number,
    private readonly replacement: string
  ) {}

  execute(): void {
    this.originalText = this.doc.replaceRange(this.index, this.length, this.replacement);
    console.log(`  [Replace] "${this.originalText}" → "${this.replacement}" at ${this.index}`);
  }

  undo(): void {
    this.doc.replaceRange(this.index, this.replacement.length, this.originalText);
    console.log(`  [Undo Replace] "${this.replacement}" → "${this.originalText}" at ${this.index}`);
  }

  serialize(): object {
    return { command: this.name, index: this.index, length: this.length, replacement: this.replacement };
  }
}

// ── Macro Command — composite command ────────────────────────────────────────

class MacroCommand implements Command {
  readonly name = "macro";
  private executed: Command[] = [];

  constructor(
    private readonly commands: Command[],
    private readonly macroName: string
  ) {}

  execute(): void {
    console.log(`  [Macro:${this.macroName}] Executing ${this.commands.length} commands`);
    this.executed = [];
    for (const cmd of this.commands) {
      cmd.execute();
      this.executed.push(cmd);
    }
  }

  undo(): void {
    console.log(`  [Macro:${this.macroName}] Undoing ${this.executed.length} commands`);
    // Undo in reverse order
    for (const cmd of [...this.executed].reverse()) {
      cmd.undo();
    }
    this.executed = [];
  }

  serialize(): object {
    return {
      command: this.name,
      macroName: this.macroName,
      steps: this.commands.map((c) => c.serialize()),
    };
  }
}

// ── Invoker — Editor with history management ──────────────────────────────────

class TextEditor {
  private readonly undoStack: Command[] = [];
  private readonly redoStack: Command[] = [];
  private readonly commandLog: object[] = [];

  constructor(public readonly document: Document) {}

  execute(command: Command): void {
    command.execute();
    this.undoStack.push(command);
    // Any new command invalidates the redo history
    this.redoStack.length = 0;
    this.commandLog.push(command.serialize());
  }

  undo(): boolean {
    const command = this.undoStack.pop();
    if (!command) {
      console.log("  [Editor] Nothing to undo");
      return false;
    }
    command.undo();
    this.redoStack.push(command);
    return true;
  }

  redo(): boolean {
    const command = this.redoStack.pop();
    if (!command) {
      console.log("  [Editor] Nothing to redo");
      return false;
    }
    command.execute();
    this.undoStack.push(command);
    return true;
  }

  // Convenience factory methods — clients use the editor, not raw commands
  insert(index: number, text: string): void {
    this.execute(new InsertCommand(this.document, index, text));
  }

  delete(index: number, length: number): void {
    this.execute(new DeleteCommand(this.document, index, length));
  }

  replace(index: number, length: number, replacement: string): void {
    this.execute(new ReplaceCommand(this.document, index, length, replacement));
  }

  // Find and replace all (batched as a macro for atomic undo)
  replaceAll(search: string, replacement: string): number {
    const content = this.document.getContent();
    const commands: Command[] = [];
    let offset = 0;
    let pos = content.indexOf(search);

    while (pos !== -1) {
      commands.push(new ReplaceCommand(this.document, pos + offset, search.length, replacement));
      offset += replacement.length - search.length;
      pos = content.indexOf(search, pos + 1);
    }

    if (commands.length > 0) {
      this.execute(new MacroCommand(commands, `replaceAll("${search}","${replacement}")`));
    }
    return commands.length;
  }

  historyInfo(): void {
    console.log(`  [History] undoStack: ${this.undoStack.length}, redoStack: ${this.redoStack.length}`);
    console.log(`  [History] ${this.commandLog.length} commands logged`);
  }
}

// ── Demo ─────────────────────────────────────────────────────────────────────

function main() {
  const doc = new Document();
  const editor = new TextEditor(doc);

  console.log("=== Building a document ===");
  editor.insert(0, "Hello, world!");
  console.log(doc.toString());

  editor.insert(7, "beautiful ");
  console.log(doc.toString());

  editor.delete(13, 1);  // remove the comma after "beautiful"
  console.log(doc.toString());

  editor.replace(0, 5, "Goodbye");
  console.log(doc.toString());

  console.log("\n=== Undo/Redo ===");
  editor.undo();
  console.log(`After undo: ${doc.toString()}`);

  editor.undo();
  console.log(`After undo: ${doc.toString()}`);

  editor.redo();
  console.log(`After redo: ${doc.toString()}`);

  editor.historyInfo();

  console.log("\n=== Macro: replaceAll ===");
  const doc2 = new Document("the quick brown fox jumps over the lazy dog");
  const editor2 = new TextEditor(doc2);
  console.log(`Before: ${doc2.toString()}`);

  const count = editor2.replaceAll("the", "a");
  console.log(`After replaceAll (${count} replacements): ${doc2.toString()}`);

  editor2.undo(); // undo all replacements atomically
  console.log(`After undoing macro: ${doc2.toString()}`);
}

main();
