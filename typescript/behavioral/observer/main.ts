/**
 * Observer Pattern — Infrastructure Metrics & Alerting
 *
 * Problem: An infrastructure monitoring system collects CPU, memory, disk, and
 * HTTP latency metrics from multiple hosts. Multiple consumers need the same
 * data stream: a real-time dashboard, Slack alerts, PagerDuty escalations, a
 * metrics aggregator, and an audit log. Tightly coupling the collector to each
 * consumer creates a fragile monolith — adding a new consumer requires changing
 * the collector, and consumers cannot be added/removed at runtime.
 *
 * Solution: The MetricsCollector is the Subject. Each consumer is an Observer
 * that implements a typed handler. Consumers subscribe to specific metric types
 * via a generic EventEmitter. The collector fires events; observers react
 * independently without knowing about each other.
 */

// ── Metric types — discriminated union for exhaustive handling ────────────────

interface BaseMetric {
  readonly host: string;
  readonly timestamp: Date;
  readonly value: number;
}

interface CpuMetric    extends BaseMetric { readonly type: "cpu";    readonly coreCount: number }
interface MemoryMetric extends BaseMetric { readonly type: "memory"; readonly totalGb: number   }
interface DiskMetric   extends BaseMetric { readonly type: "disk";   readonly mountPoint: string }
interface HttpMetric   extends BaseMetric { readonly type: "http";   readonly route: string; readonly statusCode: number }
interface ErrorMetric  extends BaseMetric { readonly type: "error";  readonly errorCode: string; readonly message: string }

type Metric = CpuMetric | MemoryMetric | DiskMetric | HttpMetric | ErrorMetric;
type MetricType = Metric["type"];

// Helper to narrow Metric to a specific subtype
type MetricOfType<T extends MetricType> = Extract<Metric, { type: T }>;

// ── Generic typed EventEmitter (Subject) ──────────────────────────────────────

type MetricHandler<T extends MetricType> = (metric: MetricOfType<T>) => void;

interface Subscription {
  unsubscribe(): void;
}

class TypedMetricBus {
  // Map<metricType, Set<handler>>
  private readonly listeners = new Map<MetricType, Set<(m: Metric) => void>>();

  on<T extends MetricType>(type: T, handler: MetricHandler<T>): Subscription {
    if (!this.listeners.has(type)) {
      this.listeners.set(type, new Set());
    }
    const bucket = this.listeners.get(type)!;
    const wrappedHandler = handler as (m: Metric) => void;
    bucket.add(wrappedHandler);

    return {
      unsubscribe: () => {
        bucket.delete(wrappedHandler);
      },
    };
  }

  onAny(handler: (metric: Metric) => void): Subscription {
    const subs: Subscription[] = (["cpu", "memory", "disk", "http", "error"] as MetricType[])
      .map((type) => this.on(type, handler as MetricHandler<typeof type>));
    return {
      unsubscribe: () => subs.forEach((s) => s.unsubscribe()),
    };
  }

  emit(metric: Metric): void {
    const bucket = this.listeners.get(metric.type);
    if (bucket) {
      for (const handler of bucket) {
        handler(metric);
      }
    }
  }
}

// ── Subject — MetricsCollector ────────────────────────────────────────────────

class MetricsCollector {
  readonly bus = new TypedMetricBus();

  // Simulate a metric arriving (in production: scraped from Prometheus, etc.)
  collect(metric: Metric): void {
    this.bus.emit(metric);
  }

  // Convenience: emit a CPU sample
  sampleCpu(host: string, usagePct: number, coreCount = 4): void {
    this.collect({ type: "cpu", host, value: usagePct, coreCount, timestamp: new Date() });
  }

  sampleMemory(host: string, usagePct: number, totalGb = 16): void {
    this.collect({ type: "memory", host, value: usagePct, totalGb, timestamp: new Date() });
  }

  sampleDisk(host: string, usagePct: number, mountPoint = "/"): void {
    this.collect({ type: "disk", host, value: usagePct, mountPoint, timestamp: new Date() });
  }

  sampleHttp(host: string, route: string, latencyMs: number, statusCode: number): void {
    this.collect({ type: "http", host, value: latencyMs, route, statusCode, timestamp: new Date() });
  }

  reportError(host: string, errorCode: string, message: string): void {
    this.collect({ type: "error", host, value: 1, errorCode, message, timestamp: new Date() });
  }
}

// ── Observers ─────────────────────────────────────────────────────────────────

interface AlertChannel {
  name: string;
  send(subject: string, body: string, severity: "info" | "warning" | "critical"): void;
}

// 1. Threshold alerter — fires Slack/PagerDuty when metrics exceed limits
class ThresholdAlerter {
  private readonly subscriptions: Subscription[] = [];

  constructor(
    private readonly collector: MetricsCollector,
    private readonly channels: AlertChannel[],
    private readonly thresholds = {
      cpu:    { warning: 75, critical: 90 },
      memory: { warning: 80, critical: 95 },
      disk:   { warning: 70, critical: 85 },
      httpP99: { warning: 500, critical: 2000 },
    }
  ) {
    this.attach();
  }

  private attach(): void {
    this.subscriptions.push(
      this.collector.bus.on("cpu", (m) => this.checkThreshold(
        m, "CPU", `${m.host} CPU at ${m.value.toFixed(1)}% (${m.coreCount} cores)`,
        this.thresholds.cpu
      )),
      this.collector.bus.on("memory", (m) => this.checkThreshold(
        m, "Memory", `${m.host} Memory at ${m.value.toFixed(1)}% of ${m.totalGb}GB`,
        this.thresholds.memory
      )),
      this.collector.bus.on("disk", (m) => this.checkThreshold(
        m, "Disk", `${m.host} Disk (${m.mountPoint}) at ${m.value.toFixed(1)}%`,
        this.thresholds.disk
      )),
      this.collector.bus.on("error", (m) => {
        this.alert("critical", `Application Error on ${m.host}`, `${m.errorCode}: ${m.message}`);
      })
    );
  }

  private checkThreshold(
    m: BaseMetric,
    label: string,
    description: string,
    thresholds: { warning: number; critical: number }
  ): void {
    if (m.value >= thresholds.critical) {
      this.alert("critical", `CRITICAL: ${label} on ${m.host}`, description);
    } else if (m.value >= thresholds.warning) {
      this.alert("warning", `WARNING: ${label} on ${m.host}`, description);
    }
  }

  private alert(severity: "info" | "warning" | "critical", subject: string, body: string): void {
    for (const channel of this.channels) {
      channel.send(subject, body, severity);
    }
  }

  detach(): void {
    this.subscriptions.forEach((s) => s.unsubscribe());
    this.subscriptions.length = 0;
  }
}

// 2. Dashboard — collects latest value per host/metric for display
class MetricsDashboard {
  // host → metricType → latest value
  private readonly data = new Map<string, Map<MetricType, number>>();
  private readonly subscriptions: Subscription[] = [];

  constructor(collector: MetricsCollector) {
    this.subscriptions.push(
      collector.bus.onAny((m) => {
        if (!this.data.has(m.host)) this.data.set(m.host, new Map());
        this.data.get(m.host)!.set(m.type, m.value);
      })
    );
  }

  printSummary(): void {
    console.log("\n[Dashboard] Current metrics:");
    for (const [host, metrics] of this.data) {
      const parts: string[] = [];
      for (const [type, value] of metrics) {
        const unit = type === "http" ? "ms" : "%";
        parts.push(`${type}=${value.toFixed(1)}${unit}`);
      }
      console.log(`  ${host.padEnd(25)} ${parts.join("  ")}`);
    }
  }

  detach(): void {
    this.subscriptions.forEach((s) => s.unsubscribe());
  }
}

// 3. HTTP SLA tracker — counts 5xx errors and slow requests per route
class SlaTracker {
  private readonly stats = new Map<string, { total: number; errors: number; slowCount: number; totalLatency: number }>();
  private readonly sub: Subscription;

  constructor(collector: MetricsCollector, private readonly slowThresholdMs = 300) {
    this.sub = collector.bus.on("http", (m) => {
      const key = `${m.host}:${m.route}`;
      const entry = this.stats.get(key) ?? { total: 0, errors: 0, slowCount: 0, totalLatency: 0 };
      entry.total++;
      entry.totalLatency += m.value;
      if (m.statusCode >= 500) entry.errors++;
      if (m.value > this.slowThresholdMs) entry.slowCount++;
      this.stats.set(key, entry);
    });
  }

  printReport(): void {
    console.log("\n[SLA Tracker] HTTP route report:");
    for (const [route, s] of this.stats) {
      const errorRate = ((s.errors / s.total) * 100).toFixed(1);
      const avgLatency = (s.totalLatency / s.total).toFixed(0);
      const slowPct = ((s.slowCount / s.total) * 100).toFixed(1);
      console.log(`  ${route.padEnd(35)} requests=${s.total}  errors=${errorRate}%  avg=${avgLatency}ms  slow=${slowPct}%`);
    }
  }

  detach(): void { this.sub.unsubscribe(); }
}

// 4. Audit log — append-only record of all critical events
class AuditLog {
  private readonly entries: Array<{ ts: string; host: string; type: string; value: number }> = [];
  private readonly sub: Subscription;

  constructor(collector: MetricsCollector, private readonly criticalThreshold = 90) {
    this.sub = collector.bus.onAny((m) => {
      if (m.value >= this.criticalThreshold || m.type === "error") {
        this.entries.push({
          ts: m.timestamp.toISOString(),
          host: m.host,
          type: m.type,
          value: m.value,
        });
      }
    });
  }

  printLog(): void {
    console.log(`\n[Audit Log] ${this.entries.length} critical event(s):`);
    this.entries.forEach((e) => {
      console.log(`  ${e.ts}  ${e.host.padEnd(20)} ${e.type.padEnd(8)} value=${e.value.toFixed(1)}`);
    });
  }

  detach(): void { this.sub.unsubscribe(); }
}

// ── Concrete alert channels ────────────────────────────────────────────────────

class SlackChannel implements AlertChannel {
  name = "Slack";
  constructor(private readonly webhook: string) {}

  send(subject: string, body: string, severity: "info" | "warning" | "critical"): void {
    const emoji = severity === "critical" ? ":red_circle:" : severity === "warning" ? ":yellow_circle:" : ":green_circle:";
    console.log(`  [Slack → ${this.webhook}] ${emoji} *${subject}*: ${body}`);
  }
}

class PagerDutyChannel implements AlertChannel {
  name = "PagerDuty";
  constructor(private readonly serviceKey: string) {}

  send(subject: string, body: string, severity: "info" | "warning" | "critical"): void {
    if (severity === "critical") {
      console.log(`  [PagerDuty → ${this.serviceKey}] INCIDENT CREATED: ${subject} — ${body}`);
    }
    // PagerDuty only handles critical alerts
  }
}

// ── Demo ─────────────────────────────────────────────────────────────────────

function main() {
  console.log("=== Infrastructure Metrics & Alerting — Observer Pattern ===\n");

  const collector = new MetricsCollector();

  // Wire up observers
  const channels: AlertChannel[] = [
    new SlackChannel("#ops-alerts"),
    new PagerDutyChannel("svc-key-prod-api"),
  ];
  const alerter   = new ThresholdAlerter(collector, channels);
  const dashboard = new MetricsDashboard(collector);
  const sla       = new SlaTracker(collector, 300);
  const audit     = new AuditLog(collector, 90);

  console.log("--- Normal traffic ---");
  collector.sampleCpu("web-01.prod", 42);
  collector.sampleCpu("web-02.prod", 55);
  collector.sampleMemory("web-01.prod", 68);
  collector.sampleHttp("web-01.prod", "/api/users", 120, 200);
  collector.sampleHttp("web-01.prod", "/api/orders", 85, 200);
  collector.sampleHttp("web-02.prod", "/api/users", 95, 200);

  console.log("\n--- CPU spike on web-01 (warning threshold) ---");
  collector.sampleCpu("web-01.prod", 78);

  console.log("\n--- Critical CPU on web-02 ---");
  collector.sampleCpu("web-02.prod", 93);

  console.log("\n--- Disk almost full ---");
  collector.sampleDisk("db-01.prod", 88, "/var/lib/postgres");

  console.log("\n--- Slow HTTP responses + 5xx errors ---");
  collector.sampleHttp("web-01.prod", "/api/orders", 1500, 200);
  collector.sampleHttp("web-01.prod", "/api/orders", 2500, 503);
  collector.sampleHttp("web-02.prod", "/api/users", 650, 500);

  console.log("\n--- Application error ---");
  collector.reportError("web-01.prod", "DB_CONNECTION_TIMEOUT", "Cannot connect to db-primary-01:5432 after 3 retries");

  // Dashboards and reports
  dashboard.printSummary();
  sla.printReport();
  audit.printLog();

  // Demonstrate dynamic unsubscription
  console.log("\n--- Detaching PagerDuty channel (maintenance window) ---");
  channels.length = 1; // keep only Slack
  console.log("\n--- Another CPU spike — only Slack fires now ---");
  collector.sampleCpu("web-01.prod", 95);

  alerter.detach();
  dashboard.detach();
  sla.detach();
  audit.detach();
}

main();
