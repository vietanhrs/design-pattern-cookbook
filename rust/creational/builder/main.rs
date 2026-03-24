// Builder Pattern — SQL Query Builder
//
// Problem: Constructing complex SQL queries involves many optional clauses
// (WHERE, JOIN, ORDER BY, LIMIT, OFFSET). Using a single constructor with
// all possible params is unergonomic and error-prone.
//
// Rust angle: The builder owns its data and returns Self for method chaining.
// The final build() consumes the builder (moves it), preventing reuse of
// a partially configured builder — enforcing the "use once" invariant.

use std::fmt;

// ── Query types ──────────────────────────────────────────────────────────────

#[derive(Debug, Clone, PartialEq)]
enum JoinType {
    Inner,
    Left,
    Right,
    Full,
}

impl fmt::Display for JoinType {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            JoinType::Inner => write!(f, "INNER JOIN"),
            JoinType::Left  => write!(f, "LEFT JOIN"),
            JoinType::Right => write!(f, "RIGHT JOIN"),
            JoinType::Full  => write!(f, "FULL OUTER JOIN"),
        }
    }
}

#[derive(Debug, Clone)]
struct JoinClause {
    join_type: JoinType,
    table: String,
    on: String,
}

#[derive(Debug, Clone, PartialEq)]
enum OrderDirection {
    Asc,
    Desc,
}

#[derive(Debug, Clone)]
struct OrderClause {
    column: String,
    direction: OrderDirection,
}

// ── The finished product ─────────────────────────────────────────────────────

#[derive(Debug)]
pub struct SqlQuery {
    table: String,
    columns: Vec<String>,
    joins: Vec<JoinClause>,
    conditions: Vec<String>,
    group_by: Vec<String>,
    having: Option<String>,
    order_by: Vec<OrderClause>,
    limit: Option<usize>,
    offset: Option<usize>,
    distinct: bool,
}

impl fmt::Display for SqlQuery {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        // SELECT clause
        let cols = if self.columns.is_empty() {
            "*".to_string()
        } else {
            self.columns.join(", ")
        };
        let distinct = if self.distinct { "DISTINCT " } else { "" };
        writeln!(f, "SELECT {}{}", distinct, cols)?;
        writeln!(f, "FROM {}", self.table)?;

        // JOINs
        for join in &self.joins {
            writeln!(f, "{} {} ON {}", join.join_type, join.table, join.on)?;
        }

        // WHERE
        if !self.conditions.is_empty() {
            writeln!(f, "WHERE {}", self.conditions.join(" AND "))?;
        }

        // GROUP BY
        if !self.group_by.is_empty() {
            writeln!(f, "GROUP BY {}", self.group_by.join(", "))?;
        }

        // HAVING
        if let Some(ref having) = self.having {
            writeln!(f, "HAVING {}", having)?;
        }

        // ORDER BY
        if !self.order_by.is_empty() {
            let parts: Vec<String> = self.order_by.iter().map(|o| {
                let dir = if o.direction == OrderDirection::Desc { "DESC" } else { "ASC" };
                format!("{} {}", o.column, dir)
            }).collect();
            writeln!(f, "ORDER BY {}", parts.join(", "))?;
        }

        // LIMIT / OFFSET
        if let Some(limit) = self.limit {
            writeln!(f, "LIMIT {}", limit)?;
        }
        if let Some(offset) = self.offset {
            writeln!(f, "OFFSET {}", offset)?;
        }

        Ok(())
    }
}

// ── Builder ───────────────────────────────────────────────────────────────────
// Each method takes `mut self` (consumes and returns Self), enabling chaining:
//   QueryBuilder::from("users").select("id").where_("active = true").build()
// This "consuming builder" pattern in Rust prevents using a builder after
// build() is called, catching misuse at compile time rather than runtime.

pub struct QueryBuilder {
    table: String,
    columns: Vec<String>,
    joins: Vec<JoinClause>,
    conditions: Vec<String>,
    group_by: Vec<String>,
    having: Option<String>,
    order_by: Vec<OrderClause>,
    limit: Option<usize>,
    offset: Option<usize>,
    distinct: bool,
}

impl QueryBuilder {
    /// Start building a query for the given table.
    pub fn from(table: &str) -> Self {
        QueryBuilder {
            table: table.to_string(),
            columns: Vec::new(),
            joins: Vec::new(),
            conditions: Vec::new(),
            group_by: Vec::new(),
            having: None,
            order_by: Vec::new(),
            limit: None,
            offset: None,
            distinct: false,
        }
    }

    pub fn select(mut self, column: &str) -> Self {
        self.columns.push(column.to_string());
        self
    }

    pub fn select_many(mut self, columns: &[&str]) -> Self {
        self.columns.extend(columns.iter().map(|c| c.to_string()));
        self
    }

    pub fn distinct(mut self) -> Self {
        self.distinct = true;
        self
    }

    pub fn join(mut self, table: &str, on: &str) -> Self {
        self.joins.push(JoinClause {
            join_type: JoinType::Inner,
            table: table.to_string(),
            on: on.to_string(),
        });
        self
    }

    pub fn left_join(mut self, table: &str, on: &str) -> Self {
        self.joins.push(JoinClause {
            join_type: JoinType::Left,
            table: table.to_string(),
            on: on.to_string(),
        });
        self
    }

    // Named where_ because `where` is a reserved keyword in Rust
    pub fn where_(mut self, condition: &str) -> Self {
        self.conditions.push(condition.to_string());
        self
    }

    pub fn and_where(mut self, condition: &str) -> Self {
        self.conditions.push(condition.to_string());
        self
    }

    pub fn group_by(mut self, column: &str) -> Self {
        self.group_by.push(column.to_string());
        self
    }

    pub fn having(mut self, condition: &str) -> Self {
        self.having = Some(condition.to_string());
        self
    }

    pub fn order_by(mut self, column: &str) -> Self {
        self.order_by.push(OrderClause {
            column: column.to_string(),
            direction: OrderDirection::Asc,
        });
        self
    }

    pub fn order_by_desc(mut self, column: &str) -> Self {
        self.order_by.push(OrderClause {
            column: column.to_string(),
            direction: OrderDirection::Desc,
        });
        self
    }

    pub fn limit(mut self, n: usize) -> Self {
        self.limit = Some(n);
        self
    }

    pub fn offset(mut self, n: usize) -> Self {
        self.offset = Some(n);
        self
    }

    /// Consume the builder and produce the immutable SqlQuery.
    /// After this call the builder is moved and can no longer be used.
    pub fn build(self) -> SqlQuery {
        SqlQuery {
            table: self.table,
            columns: self.columns,
            joins: self.joins,
            conditions: self.conditions,
            group_by: self.group_by,
            having: self.having,
            order_by: self.order_by,
            limit: self.limit,
            offset: self.offset,
            distinct: self.distinct,
        }
    }
}

fn main() {
    // Example 1: simple user lookup
    let q1 = QueryBuilder::from("users")
        .select_many(&["id", "email", "created_at"])
        .where_("active = true")
        .and_where("verified_at IS NOT NULL")
        .order_by_desc("created_at")
        .limit(20)
        .offset(40)
        .build();

    println!("=== Query 1: Paginated active users ===");
    println!("{}", q1);

    // Example 2: analytics aggregation with joins
    let q2 = QueryBuilder::from("orders o")
        .select("o.status")
        .select("COUNT(*) AS total_orders")
        .select("SUM(o.amount) AS revenue")
        .select("u.country")
        .join("users u", "u.id = o.user_id")
        .left_join("promo_codes p", "p.id = o.promo_code_id")
        .where_("o.created_at >= '2024-01-01'")
        .and_where("o.status != 'cancelled'")
        .group_by("o.status")
        .group_by("u.country")
        .having("COUNT(*) > 10")
        .order_by("u.country")
        .order_by_desc("revenue")
        .build();

    println!("=== Query 2: Revenue analytics ===");
    println!("{}", q2);

    // Example 3: distinct values
    let q3 = QueryBuilder::from("products")
        .distinct()
        .select("category")
        .where_("in_stock = true")
        .order_by("category")
        .build();

    println!("=== Query 3: Distinct in-stock categories ===");
    println!("{}", q3);
}
