/**
 * Interpreter Pattern — Query Rule Engine
 *
 * Problem: A marketing platform needs a configurable rule system where
 * business users define audience segments using boolean expressions:
 * "country = 'US' AND (plan = 'pro' OR spend > 100) AND NOT churned"
 *
 * Solution: Define a grammar for the language and an expression class for
 * each grammar rule. The interpreter walks the AST, evaluating each node.
 */

// ── Context — the data being evaluated ───────────────────────────────────────

interface UserContext {
  [key: string]: string | number | boolean;
}

// ── Abstract Expression ───────────────────────────────────────────────────────

interface Expression {
  interpret(context: UserContext): boolean;
  toString(): string;
}

// ── Terminal Expressions ──────────────────────────────────────────────────────

class EqualExpression implements Expression {
  constructor(
    private readonly field: string,
    private readonly value: string | number | boolean
  ) {}

  interpret(context: UserContext): boolean {
    return context[this.field] === this.value;
  }

  toString(): string {
    const val = typeof this.value === "string" ? `'${this.value}'` : String(this.value);
    return `${this.field} = ${val}`;
  }
}

class NotEqualExpression implements Expression {
  constructor(private readonly field: string, private readonly value: string | number | boolean) {}

  interpret(context: UserContext): boolean {
    return context[this.field] !== this.value;
  }

  toString(): string {
    const val = typeof this.value === "string" ? `'${this.value}'` : String(this.value);
    return `${this.field} != ${val}`;
  }
}

class GreaterThanExpression implements Expression {
  constructor(private readonly field: string, private readonly value: number) {}

  interpret(context: UserContext): boolean {
    return Number(context[this.field]) > this.value;
  }

  toString(): string {
    return `${this.field} > ${this.value}`;
  }
}

class LessThanExpression implements Expression {
  constructor(private readonly field: string, private readonly value: number) {}

  interpret(context: UserContext): boolean {
    return Number(context[this.field]) < this.value;
  }

  toString(): string {
    return `${this.field} < ${this.value}`;
  }
}

class BetweenExpression implements Expression {
  constructor(
    private readonly field: string,
    private readonly min: number,
    private readonly max: number
  ) {}

  interpret(context: UserContext): boolean {
    const val = Number(context[this.field]);
    return val >= this.min && val <= this.max;
  }

  toString(): string {
    return `${this.field} BETWEEN ${this.min} AND ${this.max}`;
  }
}

class InExpression implements Expression {
  constructor(private readonly field: string, private readonly values: Array<string | number>) {}

  interpret(context: UserContext): boolean {
    return this.values.includes(context[this.field] as string | number);
  }

  toString(): string {
    const vals = this.values.map((v) => (typeof v === "string" ? `'${v}'` : v)).join(", ");
    return `${this.field} IN (${vals})`;
  }
}

class TruthyExpression implements Expression {
  constructor(private readonly field: string) {}

  interpret(context: UserContext): boolean {
    return Boolean(context[this.field]);
  }

  toString(): string {
    return `${this.field} IS TRUE`;
  }
}

// ── Non-terminal (composite) Expressions ─────────────────────────────────────

class AndExpression implements Expression {
  constructor(private readonly left: Expression, private readonly right: Expression) {}

  interpret(context: UserContext): boolean {
    // Short-circuit: if left is false, skip right
    return this.left.interpret(context) && this.right.interpret(context);
  }

  toString(): string {
    return `(${this.left} AND ${this.right})`;
  }
}

class OrExpression implements Expression {
  constructor(private readonly left: Expression, private readonly right: Expression) {}

  interpret(context: UserContext): boolean {
    return this.left.interpret(context) || this.right.interpret(context);
  }

  toString(): string {
    return `(${this.left} OR ${this.right})`;
  }
}

class NotExpression implements Expression {
  constructor(private readonly expression: Expression) {}

  interpret(context: UserContext): boolean {
    return !this.expression.interpret(context);
  }

  toString(): string {
    return `NOT ${this.expression}`;
  }
}

// ── Builder helper — fluent DSL for constructing expressions ──────────────────

class RuleBuilder {
  static field(name: string) {
    return {
      equals: (value: string | number | boolean) => new EqualExpression(name, value),
      notEquals: (value: string | number | boolean) => new NotEqualExpression(name, value),
      gt: (value: number) => new GreaterThanExpression(name, value),
      lt: (value: number) => new LessThanExpression(name, value),
      between: (min: number, max: number) => new BetweenExpression(name, min, max),
      in: (values: Array<string | number>) => new InExpression(name, values),
      isTrue: () => new TruthyExpression(name),
    };
  }

  static and(left: Expression, right: Expression): AndExpression {
    return new AndExpression(left, right);
  }

  static or(left: Expression, right: Expression): OrExpression {
    return new OrExpression(left, right);
  }

  static not(expr: Expression): NotExpression {
    return new NotExpression(expr);
  }
}

// ── Segment / Rule registry ───────────────────────────────────────────────────

interface Segment {
  name: string;
  description: string;
  rule: Expression;
}

class SegmentEngine {
  private segments: Segment[] = [];

  register(segment: Segment): void {
    this.segments.push(segment);
    console.log(`[Engine] Registered segment: "${segment.name}"`);
    console.log(`         Rule: ${segment.rule}`);
  }

  evaluate(user: UserContext): string[] {
    return this.segments
      .filter((s) => s.rule.interpret(user))
      .map((s) => s.name);
  }

  matchingUsers(users: UserContext[]): Map<string, UserContext[]> {
    const result = new Map<string, UserContext[]>();
    for (const segment of this.segments) {
      const matching = users.filter((u) => segment.rule.interpret(u));
      result.set(segment.name, matching);
    }
    return result;
  }
}

// ── Demo ─────────────────────────────────────────────────────────────────────

function main() {
  const { field, and, or, not } = RuleBuilder;

  const engine = new SegmentEngine();

  // "High-value US Pro users who haven't churned"
  engine.register({
    name: "high-value-us-pro",
    description: "Active US Pro users spending over $200",
    rule: and(
      and(field("country").equals("US"), field("plan").equals("pro")),
      and(field("totalSpend").gt(200), not(field("churned").isTrue()))
    ),
  });

  // "At-risk users: free plan AND inactive for 30+ days OR low spend"
  engine.register({
    name: "at-risk",
    description: "Free-plan users who are inactive or low-spend",
    rule: and(
      field("plan").equals("free"),
      or(
        field("daysSinceActive").gt(30),
        field("totalSpend").lt(10)
      )
    ),
  });

  // "Enterprise candidates: companies with 50+ seats or spend > $1000"
  engine.register({
    name: "enterprise-candidate",
    description: "Companies ready for enterprise upsell",
    rule: or(
      field("seats").gt(50),
      and(
        field("totalSpend").gt(1000),
        field("plan").in(["pro", "business"])
      )
    ),
  });

  // "APAC region non-enterprise"
  engine.register({
    name: "apac-growth",
    description: "APAC users not on enterprise plan",
    rule: and(
      field("region").in(["APAC", "ANZ", "SEA"]),
      field("plan").notEquals("enterprise")
    ),
  });

  const users: UserContext[] = [
    { id: "usr_1", country: "US", plan: "pro", totalSpend: 450, churned: false, daysSinceActive: 2, seats: 5, region: "AMER" },
    { id: "usr_2", country: "US", plan: "free", totalSpend: 5, churned: false, daysSinceActive: 45, seats: 1, region: "AMER" },
    { id: "usr_3", country: "GB", plan: "pro", totalSpend: 1200, churned: false, daysSinceActive: 1, seats: 80, region: "EMEA" },
    { id: "usr_4", country: "JP", plan: "business", totalSpend: 800, churned: false, daysSinceActive: 5, seats: 30, region: "APAC" },
    { id: "usr_5", country: "US", plan: "pro", totalSpend: 50, churned: true, daysSinceActive: 60, seats: 2, region: "AMER" },
    { id: "usr_6", country: "AU", plan: "free", totalSpend: 0, churned: false, daysSinceActive: 3, seats: 1, region: "ANZ" },
  ];

  console.log("\n=== Per-user segment matching ===");
  for (const user of users) {
    const segments = engine.evaluate(user);
    console.log(`User ${user.id} (${user.country}, ${user.plan}, $${user.totalSpend}): [${segments.join(", ") || "no segments"}]`);
  }

  console.log("\n=== Segment sizes ===");
  const matches = engine.matchingUsers(users);
  for (const [segment, matched] of matches) {
    console.log(`  ${segment}: ${matched.length} users (${matched.map((u) => u.id).join(", ")})`);
  }
}

main();
