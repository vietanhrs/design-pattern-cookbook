package main

import (
	"fmt"
	"strconv"
	"strings"
	"unicode"
)

// Interpreter Pattern
// Scenario: Simple metric query language (like a miniature PromQL)
// Problem: A monitoring system needs to evaluate user-defined alert rules expressed
// as text expressions, e.g. "cpu > 80 AND memory > 70 OR disk == 95". Hardcoding
// every possible combination of checks is unmaintainable. We need to parse an
// expression once and evaluate it repeatedly against different metric snapshots.
//
// Go approach: Each node in the AST implements the Expr interface with an
// Evaluate(*Context) bool method. Terminal expressions (MetricExpr) look up values;
// composite expressions (AndExpr, OrExpr, NotExpr) combine child results. A
// recursive-descent parser builds the AST from a token stream. The pattern
// separates grammar from evaluation — adding a new operator means adding one struct.

// ---------- Context ----------

// Context holds the current metric snapshot for evaluation.
type Context struct {
	Metrics map[string]float64
}

func NewContext(metrics map[string]float64) *Context {
	return &Context{Metrics: metrics}
}

// ---------- Expression interface ----------

// Expr is the interpreter interface: every node knows how to evaluate itself.
type Expr interface {
	Evaluate(ctx *Context) bool
	String() string
}

// ---------- Terminal Expressions ----------

// MetricExpr compares a named metric against a literal value.
type MetricExpr struct {
	name  string
	op    string
	value float64
}

func (e *MetricExpr) Evaluate(ctx *Context) bool {
	v, ok := ctx.Metrics[e.name]
	if !ok {
		return false
	}
	switch e.op {
	case ">":
		return v > e.value
	case ">=":
		return v >= e.value
	case "<":
		return v < e.value
	case "<=":
		return v <= e.value
	case "==":
		return v == e.value
	case "!=":
		return v != e.value
	}
	return false
}

func (e *MetricExpr) String() string {
	return fmt.Sprintf("(%s %s %.2f)", e.name, e.op, e.value)
}

// BoolLiteral is a constant true/false expression (useful for testing).
type BoolLiteral struct{ value bool }

func (b *BoolLiteral) Evaluate(_ *Context) bool { return b.value }
func (b *BoolLiteral) String() string            { return strconv.FormatBool(b.value) }

// ---------- Non-terminal Expressions ----------

// AndExpr evaluates to true only when both sub-expressions are true.
type AndExpr struct{ left, right Expr }

func (e *AndExpr) Evaluate(ctx *Context) bool {
	return e.left.Evaluate(ctx) && e.right.Evaluate(ctx)
}
func (e *AndExpr) String() string {
	return fmt.Sprintf("(%s AND %s)", e.left, e.right)
}

// OrExpr evaluates to true when at least one sub-expression is true.
type OrExpr struct{ left, right Expr }

func (e *OrExpr) Evaluate(ctx *Context) bool {
	return e.left.Evaluate(ctx) || e.right.Evaluate(ctx)
}
func (e *OrExpr) String() string {
	return fmt.Sprintf("(%s OR %s)", e.left, e.right)
}

// NotExpr negates its sub-expression.
type NotExpr struct{ expr Expr }

func (e *NotExpr) Evaluate(ctx *Context) bool { return !e.expr.Evaluate(ctx) }
func (e *NotExpr) String() string              { return fmt.Sprintf("(NOT %s)", e.expr) }

// ---------- Lexer ----------

type TokenKind int

const (
	tokIdent  TokenKind = iota // metric name
	tokNumber                  // 80, 0.5 …
	tokOp                      // > >= < <= == !=
	tokAnd
	tokOr
	tokNot
	tokLParen
	tokRParen
	tokEOF
)

type Token struct {
	Kind TokenKind
	Val  string
}

func tokenize(input string) []Token {
	var tokens []Token
	i := 0
	for i < len(input) {
		ch := rune(input[i])
		if unicode.IsSpace(ch) {
			i++
			continue
		}
		// Two-char operators first
		if i+1 < len(input) {
			two := input[i : i+2]
			if two == ">=" || two == "<=" || two == "==" || two == "!=" {
				tokens = append(tokens, Token{tokOp, two})
				i += 2
				continue
			}
		}
		if ch == '>' || ch == '<' {
			tokens = append(tokens, Token{tokOp, string(ch)})
			i++
			continue
		}
		if ch == '(' {
			tokens = append(tokens, Token{tokLParen, "("})
			i++
			continue
		}
		if ch == ')' {
			tokens = append(tokens, Token{tokRParen, ")"})
			i++
			continue
		}
		// Numbers
		if unicode.IsDigit(ch) || ch == '.' {
			j := i
			for j < len(input) && (unicode.IsDigit(rune(input[j])) || input[j] == '.') {
				j++
			}
			tokens = append(tokens, Token{tokNumber, input[i:j]})
			i = j
			continue
		}
		// Keywords / identifiers
		if unicode.IsLetter(ch) || ch == '_' {
			j := i
			for j < len(input) && (unicode.IsLetter(rune(input[j])) || unicode.IsDigit(rune(input[j])) || input[j] == '_') {
				j++
			}
			word := input[i:j]
			switch strings.ToUpper(word) {
			case "AND":
				tokens = append(tokens, Token{tokAnd, word})
			case "OR":
				tokens = append(tokens, Token{tokOr, word})
			case "NOT":
				tokens = append(tokens, Token{tokNot, word})
			default:
				tokens = append(tokens, Token{tokIdent, word})
			}
			i = j
			continue
		}
		i++ // skip unknown chars
	}
	tokens = append(tokens, Token{tokEOF, ""})
	return tokens
}

// ---------- Recursive-descent parser ----------

// Parser builds an AST from the token stream.
// Grammar (simplified, left-recursive removed):
//
//	expr   = or_expr
//	or_ex  = and_ex  ("OR"  and_ex)*
//	and_ex = not_ex  ("AND" not_ex)*
//	not_ex = "NOT" not_ex | atom
//	atom   = "(" expr ")" | ident op number
type Parser struct {
	tokens []Token
	pos    int
}

func NewParser(input string) *Parser {
	return &Parser{tokens: tokenize(input)}
}

func (p *Parser) peek() Token  { return p.tokens[p.pos] }
func (p *Parser) next() Token  { t := p.tokens[p.pos]; p.pos++; return t }
func (p *Parser) expect(k TokenKind) Token {
	t := p.next()
	if t.Kind != k {
		panic(fmt.Sprintf("expected token kind %d, got %q", k, t.Val))
	}
	return t
}

func (p *Parser) Parse() Expr { return p.parseOr() }

func (p *Parser) parseOr() Expr {
	left := p.parseAnd()
	for p.peek().Kind == tokOr {
		p.next()
		right := p.parseAnd()
		left = &OrExpr{left, right}
	}
	return left
}

func (p *Parser) parseAnd() Expr {
	left := p.parseNot()
	for p.peek().Kind == tokAnd {
		p.next()
		right := p.parseNot()
		left = &AndExpr{left, right}
	}
	return left
}

func (p *Parser) parseNot() Expr {
	if p.peek().Kind == tokNot {
		p.next()
		return &NotExpr{p.parseNot()}
	}
	return p.parseAtom()
}

func (p *Parser) parseAtom() Expr {
	if p.peek().Kind == tokLParen {
		p.next()
		expr := p.parseOr()
		p.expect(tokRParen)
		return expr
	}
	name := p.expect(tokIdent).Val
	op := p.expect(tokOp).Val
	valStr := p.expect(tokNumber).Val
	val, _ := strconv.ParseFloat(valStr, 64)
	return &MetricExpr{name: name, op: op, value: val}
}

// ---------- Alert Rule ----------

type AlertRule struct {
	Name string
	Expr Expr
}

func NewAlertRule(name, expression string) AlertRule {
	return AlertRule{Name: name, Expr: NewParser(expression).Parse()}
}

func (r AlertRule) Check(ctx *Context) bool {
	return r.Expr.Evaluate(ctx)
}

// ---------- main ----------

func main() {
	fmt.Println("=== Interpreter Pattern: Metric Alert Rule Engine ===\n")

	// Define alert rules using the DSL.
	rules := []AlertRule{
		NewAlertRule("HighCPU", "cpu > 80"),
		NewAlertRule("MemoryPressure", "memory >= 70 AND swap > 50"),
		NewAlertRule("DiskCritical", "disk > 90 OR (disk > 80 AND iops > 500)"),
		NewAlertRule("SystemUnhealthy", "cpu > 85 AND (memory > 80 OR disk > 90)"),
		NewAlertRule("NotIdle", "NOT (cpu < 10 AND memory < 30)"),
	}

	// Print the parsed AST for each rule.
	fmt.Println("--- Parsed rule ASTs ---")
	for _, r := range rules {
		fmt.Printf("  %-20s => %s\n", r.Name, r.Expr)
	}

	// Evaluate against different metric snapshots.
	snapshots := []struct {
		label   string
		metrics map[string]float64
	}{
		{"healthy server", map[string]float64{
			"cpu": 15, "memory": 25, "swap": 10, "disk": 60, "iops": 100,
		}},
		{"cpu spike", map[string]float64{
			"cpu": 92, "memory": 50, "swap": 20, "disk": 70, "iops": 200,
		}},
		{"memory + swap pressure", map[string]float64{
			"cpu": 40, "memory": 75, "swap": 60, "disk": 65, "iops": 300,
		}},
		{"full crisis", map[string]float64{
			"cpu": 97, "memory": 88, "swap": 80, "disk": 95, "iops": 600,
		}},
	}

	for _, snap := range snapshots {
		fmt.Printf("\n--- Snapshot: %s %v ---\n", snap.label, snap.metrics)
		ctx := NewContext(snap.metrics)
		for _, rule := range rules {
			result := rule.Check(ctx)
			status := "  OK"
			if result {
				status = "FIRE"
			}
			fmt.Printf("  [%s] %s\n", status, rule.Name)
		}
	}
}
