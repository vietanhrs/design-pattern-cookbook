// Interpreter — Metrics Alert DSL
//
// Problem: A monitoring system needs a small expression language to define
// alert conditions. Operations like `(cpu + mem) / 2 > 80` or
// `AND(cpu > 90, latency > 500)` must be parsed, stored, and re-evaluated
// against live metric snapshots.
//
// Rust angle: The AST is a recursive enum — each variant IS an expression.
// Recursive enums require Box<T> to break the infinite-size cycle. Pattern
// matching on the enum replaces the Visitor-style double-dispatch of OOP
// interpreters. Helper constructors keep expression-building ergonomic.

use std::collections::HashMap;
use std::fmt;

// ── Evaluation Context ─────────────────────────────────────────────────────

#[derive(Debug, Clone, Default)]
pub struct Context {
    metrics: HashMap<String, f64>,
}

impl Context {
    pub fn new() -> Self { Self::default() }

    pub fn set(mut self, name: &str, value: f64) -> Self {
        self.metrics.insert(name.to_string(), value);
        self
    }

    pub fn get(&self, name: &str) -> Option<f64> {
        self.metrics.get(name).copied()
    }
}

// ── AST ────────────────────────────────────────────────────────────────────
// Each variant corresponds to a grammar rule. Recursive variants use Box<Expr>
// to give the compiler a concrete, finite size for the enum on the stack.

#[derive(Debug, Clone)]
pub enum Expr {
    // Terminals
    Literal(f64),
    Variable(String),

    // Arithmetic
    Add(Box<Expr>, Box<Expr>),
    Sub(Box<Expr>, Box<Expr>),
    Mul(Box<Expr>, Box<Expr>),
    Div(Box<Expr>, Box<Expr>),
    Neg(Box<Expr>),

    // Comparisons — evaluate to 1.0 (true) or 0.0 (false)
    Gt(Box<Expr>, Box<Expr>),
    Lt(Box<Expr>, Box<Expr>),
    Gte(Box<Expr>, Box<Expr>),
    Lte(Box<Expr>, Box<Expr>),
    Eq(Box<Expr>, Box<Expr>),

    // Logical
    And(Box<Expr>, Box<Expr>),
    Or(Box<Expr>, Box<Expr>),
    Not(Box<Expr>),

    // Built-in aggregate functions
    Avg(Vec<Expr>),
    Max(Vec<Expr>),
    Min(Vec<Expr>),

    // Ternary: if cond != 0 then a else b
    IfElse { cond: Box<Expr>, then: Box<Expr>, otherwise: Box<Expr> },
}

#[derive(Debug, PartialEq)]
pub struct EvalError(pub String);

impl fmt::Display for EvalError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "EvalError: {}", self.0)
    }
}

fn b2f(b: bool) -> f64 { if b { 1.0 } else { 0.0 } }

impl Expr {
    pub fn eval(&self, ctx: &Context) -> Result<f64, EvalError> {
        match self {
            Expr::Literal(n)    => Ok(*n),
            Expr::Variable(key) => ctx.get(key)
                .ok_or_else(|| EvalError(format!("unknown metric '{key}'"))),

            Expr::Add(l, r) => Ok(l.eval(ctx)? + r.eval(ctx)?),
            Expr::Sub(l, r) => Ok(l.eval(ctx)? - r.eval(ctx)?),
            Expr::Mul(l, r) => Ok(l.eval(ctx)? * r.eval(ctx)?),
            Expr::Div(l, r) => {
                let d = r.eval(ctx)?;
                if d == 0.0 { return Err(EvalError("division by zero".into())); }
                Ok(l.eval(ctx)? / d)
            }
            Expr::Neg(e) => Ok(-e.eval(ctx)?),

            Expr::Gt(l, r)  => Ok(b2f(l.eval(ctx)? >  r.eval(ctx)?)),
            Expr::Lt(l, r)  => Ok(b2f(l.eval(ctx)? <  r.eval(ctx)?)),
            Expr::Gte(l, r) => Ok(b2f(l.eval(ctx)? >= r.eval(ctx)?)),
            Expr::Lte(l, r) => Ok(b2f(l.eval(ctx)? <= r.eval(ctx)?)),
            Expr::Eq(l, r)  => Ok(b2f((l.eval(ctx)? - r.eval(ctx)?).abs() < f64::EPSILON)),

            Expr::And(l, r) => Ok(b2f(l.eval(ctx)? != 0.0 && r.eval(ctx)? != 0.0)),
            Expr::Or(l, r)  => Ok(b2f(l.eval(ctx)? != 0.0 || r.eval(ctx)? != 0.0)),
            Expr::Not(e)    => Ok(b2f(e.eval(ctx)? == 0.0)),

            Expr::Avg(exprs) => {
                if exprs.is_empty() { return Err(EvalError("avg() needs ≥1 arg".into())); }
                let vs = eval_all(exprs, ctx)?;
                Ok(vs.iter().sum::<f64>() / vs.len() as f64)
            }
            Expr::Max(exprs) => {
                if exprs.is_empty() { return Err(EvalError("max() needs ≥1 arg".into())); }
                eval_all(exprs, ctx)?
                    .into_iter()
                    .reduce(f64::max)
                    .ok_or_else(|| EvalError("max() failed".into()))
            }
            Expr::Min(exprs) => {
                if exprs.is_empty() { return Err(EvalError("min() needs ≥1 arg".into())); }
                eval_all(exprs, ctx)?
                    .into_iter()
                    .reduce(f64::min)
                    .ok_or_else(|| EvalError("min() failed".into()))
            }
            Expr::IfElse { cond, then, otherwise } => {
                if cond.eval(ctx)? != 0.0 { then.eval(ctx) } else { otherwise.eval(ctx) }
            }
        }
    }
}

fn eval_all(exprs: &[Expr], ctx: &Context) -> Result<Vec<f64>, EvalError> {
    exprs.iter().map(|e| e.eval(ctx)).collect()
}

// ── DSL Builder Functions ──────────────────────────────────────────────────
// These free functions reduce Box::new noise when constructing ASTs.

pub fn lit(n: f64) -> Expr         { Expr::Literal(n) }
pub fn var(s: &str) -> Expr        { Expr::Variable(s.to_string()) }
pub fn add(a: Expr, b: Expr) -> Expr { Expr::Add(Box::new(a), Box::new(b)) }
pub fn sub(a: Expr, b: Expr) -> Expr { Expr::Sub(Box::new(a), Box::new(b)) }
pub fn mul(a: Expr, b: Expr) -> Expr { Expr::Mul(Box::new(a), Box::new(b)) }
pub fn div(a: Expr, b: Expr) -> Expr { Expr::Div(Box::new(a), Box::new(b)) }
pub fn neg(a: Expr) -> Expr          { Expr::Neg(Box::new(a)) }
pub fn gt(a: Expr, b: Expr) -> Expr  { Expr::Gt(Box::new(a), Box::new(b)) }
pub fn lt(a: Expr, b: Expr) -> Expr  { Expr::Lt(Box::new(a), Box::new(b)) }
pub fn gte(a: Expr, b: Expr) -> Expr { Expr::Gte(Box::new(a), Box::new(b)) }
pub fn and(a: Expr, b: Expr) -> Expr { Expr::And(Box::new(a), Box::new(b)) }
pub fn or(a: Expr, b: Expr) -> Expr  { Expr::Or(Box::new(a), Box::new(b)) }
pub fn not(a: Expr) -> Expr          { Expr::Not(Box::new(a)) }
pub fn avg(exprs: Vec<Expr>) -> Expr { Expr::Avg(exprs) }
pub fn max(exprs: Vec<Expr>) -> Expr { Expr::Max(exprs) }
pub fn ite(c: Expr, t: Expr, e: Expr) -> Expr {
    Expr::IfElse { cond: Box::new(c), then: Box::new(t), otherwise: Box::new(e) }
}

// ── Alert Rule ─────────────────────────────────────────────────────────────

pub struct AlertRule {
    name: String,
    condition: Expr,
    severity: Severity,
    message: String,
}

#[derive(Debug)]
pub enum Severity { Info, Warning, Critical }

impl fmt::Display for Severity {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Severity::Info     => write!(f, "INFO"),
            Severity::Warning  => write!(f, "WARN"),
            Severity::Critical => write!(f, "CRIT"),
        }
    }
}

impl AlertRule {
    pub fn new(name: &str, condition: Expr, severity: Severity, message: &str) -> Self {
        Self { name: name.to_string(), condition, severity, message: message.to_string() }
    }

    pub fn check(&self, ctx: &Context) -> Option<String> {
        match self.condition.eval(ctx) {
            Ok(v) if v != 0.0 => Some(format!("[{}] {}: {}", self.severity, self.name, self.message)),
            Ok(_)              => None,
            Err(e)             => Some(format!("[ERROR] {}: {}", self.name, e.0)),
        }
    }
}

fn main() {
    println!("=== Interpreter Pattern: Metrics Alert DSL ===\n");

    // Snapshot of current system metrics
    let ctx = Context::new()
        .set("cpu",         87.5)
        .set("mem",         72.3)
        .set("disk_wait",   12.8)
        .set("req_rate",  1450.0)
        .set("error_rate",   0.031)
        .set("p99_ms",      342.0)
        .set("connections", 2800.0)
        .set("max_conn",    3000.0);

    println!("Live metrics:");
    let mut metrics: Vec<_> = ctx.metrics.iter().collect();
    metrics.sort_by_key(|(k, _)| k.as_str());
    for (k, v) in &metrics {
        println!("  {k:15} = {v:.2}");
    }

    // Alert rules defined as DSL expressions
    let rules = vec![
        AlertRule::new(
            "HighCPU",
            gt(var("cpu"), lit(85.0)),
            Severity::Warning,
            "CPU usage above 85%",
        ),
        AlertRule::new(
            "SystemOverload",
            and(gt(var("cpu"), lit(80.0)), gt(var("mem"), lit(70.0))),
            Severity::Critical,
            "Both CPU and memory under heavy load",
        ),
        AlertRule::new(
            "HighErrorRate",
            gt(mul(var("error_rate"), lit(100.0)), lit(1.0)),
            Severity::Critical,
            "Error rate exceeds 1%",
        ),
        AlertRule::new(
            "LatencyBreach",
            gt(var("p99_ms"), lit(300.0)),
            Severity::Warning,
            "P99 latency exceeds 300 ms SLA",
        ),
        AlertRule::new(
            "ConnPoolNearFull",
            gt(div(var("connections"), var("max_conn")), lit(0.9)),
            Severity::Warning,
            "Connection pool >90% saturated",
        ),
        AlertRule::new(
            "AvgResourceHigh",
            gt(avg(vec![var("cpu"), var("mem")]), lit(75.0)),
            Severity::Info,
            "Average CPU+memory above 75%",
        ),
    ];

    println!("\n--- Alert evaluation (high load scenario) ---");
    let mut fired = 0;
    for rule in &rules {
        if let Some(alert) = rule.check(&ctx) {
            println!("  FIRE  {alert}");
            fired += 1;
        }
    }
    if fired == 0 { println!("  All clear."); }

    // Direct expression evaluation
    println!("\n--- Direct expression evaluation ---");

    let conn_pct = mul(div(var("connections"), var("max_conn")), lit(100.0));
    println!("  Connection pool utilization : {:.1}%", conn_pct.eval(&ctx).unwrap());

    let health = sub(
        lit(100.0),
        avg(vec![var("cpu"), var("mem"), mul(var("error_rate"), lit(100.0))]),
    );
    println!("  Composite health score      : {:.1} / 100", health.eval(&ctx).unwrap());

    // Ternary: categorise latency
    let latency_label = ite(
        gt(var("p99_ms"), lit(500.0)),
        lit(3.0), // critical
        ite(gt(var("p99_ms"), lit(200.0)), lit(2.0), lit(1.0)),
    );
    let level = latency_label.eval(&ctx).unwrap() as u8;
    let label = ["ok", "ok", "degraded", "critical"][level as usize];
    println!("  Latency category            : {label} (level {level})");

    println!("\n--- After scaling out (reduced load) ---");
    let ctx2 = ctx.set("cpu", 41.0).set("mem", 44.5);
    fired = 0;
    for rule in &rules {
        if let Some(alert) = rule.check(&ctx2) {
            println!("  FIRE  {alert}");
            fired += 1;
        }
    }
    if fired == 0 { println!("  All clear — no alerts firing."); }

    // Edge-case: undefined variable
    println!("\n--- Error handling ---");
    let bad = gt(var("nonexistent"), lit(0.0));
    match bad.eval(&ctx2) {
        Ok(v)  => println!("  result = {v}"),
        Err(e) => println!("  {e}"),
    }
}
