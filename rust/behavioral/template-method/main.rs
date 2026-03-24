/// # Template Method Pattern
///
/// Defines the skeleton of an algorithm in a base operation, deferring some
/// steps to subclasses/implementors. Template Method lets subclasses redefine
/// certain steps of an algorithm without changing the algorithm's structure.
///
/// ## Real-World Scenario: Data Mining Pipeline
/// Different data sources (CSV, JSON, database) share the same pipeline:
/// open → extract → parse → analyze → report → close
/// But each source implements extraction/parsing differently.

use std::collections::HashMap;

// ─── Template (Trait with default methods) ───────────────────────────────────

/// In Rust, the Template Method pattern uses a trait with:
/// - Default methods for the invariant algorithm skeleton
/// - Required methods for the steps that vary
/// - Optional hook methods with empty default implementations
trait DataMiner {
    // ── Required steps (must be implemented) ──────────────────────────────

    fn source_name(&self) -> &str;
    fn extract_raw_data(&self) -> Vec<String>;
    fn parse_record(&self, raw: &str) -> Option<HashMap<String, String>>;

    // ── Hook methods (optional overrides) ─────────────────────────────────

    fn before_analysis(&self, _records: &[HashMap<String, String>]) {
        // Default: no-op. Subclasses can override to add pre-processing.
    }

    fn after_analysis(&self, _stats: &AnalysisResult) {
        // Default: no-op. Subclasses can override for cleanup.
    }

    // ── Template method (the invariant skeleton) ──────────────────────────

    /// This is the template method. It defines the algorithm's structure.
    /// Individual steps can be customized, but the flow cannot.
    fn mine(&self) -> AnalysisResult {
        println!("📊 Starting data mining from: {}", self.source_name());

        // Step 1: Extract
        let raw_data = self.extract_raw_data();
        println!("  📥 Extracted {} raw records", raw_data.len());

        // Step 2: Parse
        let records: Vec<HashMap<String, String>> = raw_data
            .iter()
            .filter_map(|raw| self.parse_record(raw))
            .collect();
        println!("  🔍 Parsed {} valid records", records.len());

        // Step 3: Hook - before analysis
        self.before_analysis(&records);

        // Step 4: Analyze (shared logic)
        let stats = self.analyze(&records);
        println!("  📈 Analysis complete: {} unique fields", stats.field_counts.len());

        // Step 5: Hook - after analysis
        self.after_analysis(&stats);

        // Step 6: Report
        self.report(&stats);

        stats
    }

    // ── Shared implementation (not meant to be overridden) ────────────────

    fn analyze(&self, records: &[HashMap<String, String>]) -> AnalysisResult {
        let mut field_counts: HashMap<String, usize> = HashMap::new();
        for record in records {
            for key in record.keys() {
                *field_counts.entry(key.clone()).or_insert(0) += 1;
            }
        }
        AnalysisResult {
            source: self.source_name().to_string(),
            total_records: records.len(),
            field_counts,
        }
    }

    fn report(&self, stats: &AnalysisResult) {
        println!("\n  ┌─── Report: {} ───", stats.source);
        println!("  │ Total records: {}", stats.total_records);
        for (field, count) in &stats.field_counts {
            println!("  │ Field '{}': {} occurrences", field, count);
        }
        println!("  └────────────────────────────\n");
    }
}

#[derive(Debug)]
struct AnalysisResult {
    source: String,
    total_records: usize,
    field_counts: HashMap<String, usize>,
}

// ─── Concrete Implementations ────────────────────────────────────────────────

/// CSV data miner
struct CsvMiner {
    data: Vec<String>,
}

impl CsvMiner {
    fn new() -> Self {
        CsvMiner {
            data: vec![
                "name,age,city".to_string(),
                "Alice,30,Hanoi".to_string(),
                "Bob,25,HCMC".to_string(),
                "Charlie,35,Danang".to_string(),
            ],
        }
    }
}

impl DataMiner for CsvMiner {
    fn source_name(&self) -> &str {
        "CSV File"
    }

    fn extract_raw_data(&self) -> Vec<String> {
        // Skip header row
        self.data[1..].to_vec()
    }

    fn parse_record(&self, raw: &str) -> Option<HashMap<String, String>> {
        let headers = vec!["name", "age", "city"];
        let values: Vec<&str> = raw.split(',').collect();
        if values.len() != headers.len() {
            return None;
        }
        let mut map = HashMap::new();
        for (h, v) in headers.iter().zip(values.iter()) {
            map.insert(h.to_string(), v.to_string());
        }
        Some(map)
    }
}

/// JSON data miner (simulated)
struct JsonMiner {
    data: Vec<String>,
}

impl JsonMiner {
    fn new() -> Self {
        JsonMiner {
            data: vec![
                r#"{"product":"Laptop","price":"1200","stock":"45"}"#.to_string(),
                r#"{"product":"Phone","price":"800","stock":"120"}"#.to_string(),
                r#"{"product":"Tablet","price":"500"}"#.to_string(), // missing stock
            ],
        }
    }
}

impl DataMiner for JsonMiner {
    fn source_name(&self) -> &str {
        "JSON API"
    }

    fn extract_raw_data(&self) -> Vec<String> {
        self.data.clone()
    }

    fn parse_record(&self, raw: &str) -> Option<HashMap<String, String>> {
        // Simple manual JSON parsing (no serde dependency)
        let trimmed = raw.trim().trim_start_matches('{').trim_end_matches('}');
        let mut map = HashMap::new();
        for pair in trimmed.split(',') {
            let kv: Vec<&str> = pair.splitn(2, ':').collect();
            if kv.len() == 2 {
                let key = kv[0].trim().trim_matches('"').to_string();
                let val = kv[1].trim().trim_matches('"').to_string();
                map.insert(key, val);
            }
        }
        if map.is_empty() {
            None
        } else {
            Some(map)
        }
    }

    /// Override hook: log that we're processing API data
    fn before_analysis(&self, records: &[HashMap<String, String>]) {
        let with_stock: usize = records.iter().filter(|r| r.contains_key("stock")).count();
        println!(
            "  ⚙️  Pre-analysis hook: {}/{} records have stock info",
            with_stock,
            records.len()
        );
    }

    fn after_analysis(&self, _stats: &AnalysisResult) {
        println!("  🔌 Post-analysis hook: Closing API connection");
    }
}

// ─── Demo ────────────────────────────────────────────────────────────────────

fn main() {
    println!("=== Template Method Pattern: Data Mining Pipeline ===\n");

    let csv_miner = CsvMiner::new();
    csv_miner.mine();

    println!("═══════════════════════════════════════════════\n");

    let json_miner = JsonMiner::new();
    json_miner.mine();
}
