/// # Strategy Pattern
///
/// Defines a family of algorithms, encapsulates each one, and makes them
/// interchangeable. Strategy lets the algorithm vary independently from
/// clients that use it.
///
/// ## Real-World Scenario: Data Compression System
/// Different compression algorithms (gzip, lz4, zstd) can be swapped at
/// runtime depending on the use case (speed vs ratio vs compatibility).

use std::collections::HashMap;

// ─── Strategy Trait ──────────────────────────────────────────────────────────

/// In Rust, strategies are naturally expressed as trait objects.
/// For simple cases, closures (Fn traits) work even better.
trait CompressionStrategy {
    fn compress(&self, data: &[u8]) -> Vec<u8>;
    fn decompress(&self, data: &[u8]) -> Vec<u8>;
    fn name(&self) -> &str;
}

// ─── Concrete Strategies ─────────────────────────────────────────────────────

/// Simulates gzip: good compression ratio, moderate speed
struct GzipStrategy;

impl CompressionStrategy for GzipStrategy {
    fn compress(&self, data: &[u8]) -> Vec<u8> {
        // Simulate compression by run-length encoding
        let mut result = vec![0x1F, 0x8B]; // gzip magic bytes
        let mut i = 0;
        while i < data.len() {
            let byte = data[i];
            let mut count: u8 = 1;
            while i + count as usize < data.len()
                && data[i + count as usize] == byte
                && count < 255
            {
                count += 1;
            }
            result.push(count);
            result.push(byte);
            i += count as usize;
        }
        result
    }

    fn decompress(&self, data: &[u8]) -> Vec<u8> {
        let mut result = Vec::new();
        let mut i = 2; // skip magic bytes
        while i + 1 < data.len() {
            let count = data[i] as usize;
            let byte = data[i + 1];
            result.extend(std::iter::repeat(byte).take(count));
            i += 2;
        }
        result
    }

    fn name(&self) -> &str {
        "gzip"
    }
}

/// Simulates LZ4: fast compression, lower ratio
struct Lz4Strategy;

impl CompressionStrategy for Lz4Strategy {
    fn compress(&self, data: &[u8]) -> Vec<u8> {
        // Simulate LZ4: just stores length + data (fast, minimal compression)
        let mut result = vec![0x04, 0x22]; // lz4 magic
        result.push(data.len() as u8);
        result.extend_from_slice(data);
        result
    }

    fn decompress(&self, data: &[u8]) -> Vec<u8> {
        if data.len() > 3 {
            data[3..].to_vec()
        } else {
            Vec::new()
        }
    }

    fn name(&self) -> &str {
        "lz4"
    }
}

/// Simulates no compression (passthrough)
struct NoCompression;

impl CompressionStrategy for NoCompression {
    fn compress(&self, data: &[u8]) -> Vec<u8> {
        data.to_vec()
    }

    fn decompress(&self, data: &[u8]) -> Vec<u8> {
        data.to_vec()
    }

    fn name(&self) -> &str {
        "none"
    }
}

// ─── Context ─────────────────────────────────────────────────────────────────

struct FileCompressor {
    strategy: Box<dyn CompressionStrategy>,
    /// Simulated file storage
    storage: HashMap<String, Vec<u8>>,
}

impl FileCompressor {
    fn new(strategy: Box<dyn CompressionStrategy>) -> Self {
        FileCompressor {
            strategy,
            storage: HashMap::new(),
        }
    }

    fn set_strategy(&mut self, strategy: Box<dyn CompressionStrategy>) {
        println!("🔄 Switching compression to: {}", strategy.name());
        self.strategy = strategy;
    }

    fn store(&mut self, filename: &str, data: &[u8]) {
        let compressed = self.strategy.compress(data);
        let ratio = if data.is_empty() {
            0.0
        } else {
            compressed.len() as f64 / data.len() as f64 * 100.0
        };
        println!(
            "  💾 Storing '{}': {} bytes → {} bytes ({:.1}%) [{}]",
            filename,
            data.len(),
            compressed.len(),
            ratio,
            self.strategy.name()
        );
        self.storage.insert(filename.to_string(), compressed);
    }

    fn retrieve(&self, filename: &str) -> Option<Vec<u8>> {
        self.storage.get(filename).map(|compressed| {
            let data = self.strategy.decompress(compressed);
            println!(
                "  📂 Retrieved '{}': {} bytes → {} bytes",
                filename,
                compressed.len(),
                data.len()
            );
            data
        })
    }
}

// ─── Bonus: Function-based strategy using closures ───────────────────────────

/// In Rust, simple strategies are often just closures.
/// This is more idiomatic for single-method strategies.
fn apply_transform(data: &[u8], transform: &dyn Fn(&[u8]) -> Vec<u8>) -> Vec<u8> {
    transform(data)
}

// ─── Demo ────────────────────────────────────────────────────────────────────

fn main() {
    println!("=== Strategy Pattern: Data Compression ===\n");

    let mut compressor = FileCompressor::new(Box::new(GzipStrategy));

    // Store with gzip
    let log_data = b"AAAAAABBBBCCCCCCCCDDDD";
    compressor.store("server.log", log_data);

    // Switch to LZ4 for speed-sensitive data
    compressor.set_strategy(Box::new(Lz4Strategy));
    let metrics = b"cpu=45,mem=72,disk=30";
    compressor.store("metrics.dat", metrics);

    // No compression for tiny files
    compressor.set_strategy(Box::new(NoCompression));
    compressor.store("config.txt", b"debug=true");

    println!("\n--- Retrieving files ---");
    compressor.set_strategy(Box::new(GzipStrategy));
    if let Some(data) = compressor.retrieve("server.log") {
        println!("    Content: {:?}", String::from_utf8_lossy(&data));
    }

    // ─── Closure-based strategy (idiomatic Rust alternative) ─────────────

    println!("\n=== Closure-based Strategy ===\n");

    let data = b"Hello, World!";

    let to_upper = |d: &[u8]| -> Vec<u8> { d.iter().map(|b| b.to_ascii_uppercase()).collect() };

    let reversed = |d: &[u8]| -> Vec<u8> {
        let mut v = d.to_vec();
        v.reverse();
        v
    };

    let upper = apply_transform(data, &to_upper);
    println!(
        "  Upper: {}",
        String::from_utf8_lossy(&upper)
    );

    let rev = apply_transform(data, &reversed);
    println!(
        "  Reversed: {}",
        String::from_utf8_lossy(&rev)
    );
}
