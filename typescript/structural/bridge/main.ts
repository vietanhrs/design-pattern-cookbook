/**
 * Bridge Pattern — Cross-Platform Notification System
 *
 * Problem: An alert system must send different alert types (Critical, Warning,
 * Info) across multiple channels (Email, SMS, Slack). A naive class hierarchy
 * explodes: CriticalEmailAlert, CriticalSmsAlert, WarningEmailAlert… 3×3 = 9
 * classes for 3 alert types × 3 channels. Each new alert type or channel
 * multiplies the class count.
 *
 * Solution: Bridge separates the abstraction (Alert) from its implementation
 * (Channel). Both can evolve independently. Adding a new channel requires one
 * new class; adding a new alert type requires one new class — not N×M.
 */

// ── Implementation interface (the "platform" side of the bridge) ──────────────

interface NotificationChannel {
  readonly name: string;
  deliver(payload: ChannelPayload): Promise<DeliveryReceipt>;
}

interface ChannelPayload {
  recipient: string;
  subject: string;
  body: string;
  priority: "low" | "medium" | "high" | "critical";
  metadata?: Record<string, string>;
}

interface DeliveryReceipt {
  channelName: string;
  messageId: string;
  deliveredAt: Date;
  recipient: string;
}

// ── Concrete Implementations ──────────────────────────────────────────────────

class EmailChannel implements NotificationChannel {
  readonly name = "email";

  async deliver(payload: ChannelPayload): Promise<DeliveryReceipt> {
    const msgId = `email_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`;
    console.log(`[Email] To: ${payload.recipient}`);
    console.log(`[Email] Subject: [${payload.priority.toUpperCase()}] ${payload.subject}`);
    console.log(`[Email] Body: ${payload.body}\n`);
    return { channelName: this.name, messageId: msgId, deliveredAt: new Date(), recipient: payload.recipient };
  }
}

class SmsChannel implements NotificationChannel {
  readonly name = "sms";
  private readonly SMS_LIMIT = 160;

  async deliver(payload: ChannelPayload): Promise<DeliveryReceipt> {
    const msgId = `sms_${Date.now()}`;
    const text = `[${payload.priority.toUpperCase()}] ${payload.subject}: ${payload.body}`;
    const truncated = text.length > this.SMS_LIMIT ? text.slice(0, this.SMS_LIMIT - 3) + "..." : text;
    console.log(`[SMS] To: ${payload.recipient}: "${truncated}"\n`);
    return { channelName: this.name, messageId: msgId, deliveredAt: new Date(), recipient: payload.recipient };
  }
}

class SlackChannel implements NotificationChannel {
  readonly name = "slack";

  constructor(private readonly workspaceId: string) {}

  private priorityEmoji(p: ChannelPayload["priority"]): string {
    return { low: "ℹ️", medium: "⚠️", high: "🔴", critical: "🚨" }[p];
  }

  async deliver(payload: ChannelPayload): Promise<DeliveryReceipt> {
    const msgId = `slack_${Date.now()}`;
    const emoji = this.priorityEmoji(payload.priority);
    console.log(`[Slack][${this.workspaceId}] Channel: ${payload.recipient}`);
    console.log(`[Slack] ${emoji} *${payload.subject}*\n${payload.body}\n`);
    return { channelName: this.name, messageId: msgId, deliveredAt: new Date(), recipient: payload.recipient };
  }
}

class PagerDutyChannel implements NotificationChannel {
  readonly name = "pagerduty";

  async deliver(payload: ChannelPayload): Promise<DeliveryReceipt> {
    const msgId = `pd_${Date.now()}`;
    // Only page for high/critical
    if (payload.priority === "low" || payload.priority === "medium") {
      console.log(`[PagerDuty] Skipping low-priority alert (${payload.priority})\n`);
    } else {
      console.log(`[PagerDuty] INCIDENT TRIGGERED: ${payload.subject}`);
      console.log(`[PagerDuty] On-call: ${payload.recipient} — ${payload.body}\n`);
    }
    return { channelName: this.name, messageId: msgId, deliveredAt: new Date(), recipient: payload.recipient };
  }
}

// ── Abstraction (the "alert type" side of the bridge) ────────────────────────

abstract class Alert {
  // The bridge: abstraction holds a reference to the implementation
  constructor(protected readonly channel: NotificationChannel) {}

  abstract send(recipient: string, message: string, context?: Record<string, string>): Promise<DeliveryReceipt>;
}

// ── Refined Abstractions ──────────────────────────────────────────────────────

class CriticalAlert extends Alert {
  async send(recipient: string, message: string, context?: Record<string, string>): Promise<DeliveryReceipt> {
    return this.channel.deliver({
      recipient,
      subject: "CRITICAL SYSTEM ALERT",
      body: `${message}\n\nImmediate action required. This alert was escalated automatically.`,
      priority: "critical",
      metadata: { ...context, escalated: "true" },
    });
  }
}

class SecurityAlert extends Alert {
  async send(recipient: string, message: string, context?: Record<string, string>): Promise<DeliveryReceipt> {
    const timestamp = new Date().toISOString();
    return this.channel.deliver({
      recipient,
      subject: "Security Alert Detected",
      body: `Security event at ${timestamp}:\n${message}`,
      priority: "high",
      metadata: { ...context, alertType: "security", timestamp },
    });
  }
}

class DeploymentAlert extends Alert {
  constructor(
    channel: NotificationChannel,
    private readonly environment: string
  ) {
    super(channel);
  }

  async send(recipient: string, message: string, context?: Record<string, string>): Promise<DeliveryReceipt> {
    return this.channel.deliver({
      recipient,
      subject: `Deployment Update [${this.environment.toUpperCase()}]`,
      body: message,
      priority: this.environment === "production" ? "high" : "medium",
      metadata: { ...context, environment: this.environment },
    });
  }
}

class InfoAlert extends Alert {
  async send(recipient: string, message: string, context?: Record<string, string>): Promise<DeliveryReceipt> {
    return this.channel.deliver({
      recipient,
      subject: "System Notification",
      body: message,
      priority: "low",
      metadata: context,
    });
  }
}

// ── Multi-channel alert (uses multiple channels) ──────────────────────────────

class MultiChannelAlert {
  private alerts: Alert[];

  constructor(alertFactory: (channel: NotificationChannel) => Alert, channels: NotificationChannel[]) {
    this.alerts = channels.map(alertFactory);
  }

  async send(recipient: string, message: string, context?: Record<string, string>): Promise<DeliveryReceipt[]> {
    return Promise.all(this.alerts.map((a) => a.send(recipient, message, context)));
  }
}

// ── Demo ─────────────────────────────────────────────────────────────────────

async function main() {
  const emailChannel = new EmailChannel();
  const smsChannel = new SmsChannel();
  const slackChannel = new SlackChannel("acme-corp");
  const pagerDutyChannel = new PagerDutyChannel();

  console.log("=== Critical Alert via PagerDuty ===");
  const criticalPD = new CriticalAlert(pagerDutyChannel);
  await criticalPD.send("sre-oncall", "Database primary is unreachable. Replica lag > 60s.", {
    service: "postgres-primary",
    region: "us-east-1",
  });

  console.log("=== Security Alert via Email ===");
  const securityEmail = new SecurityAlert(emailChannel);
  await securityEmail.send("security-team@example.com", "Multiple failed login attempts from IP 203.0.113.42", {
    ip: "203.0.113.42",
    attempts: "47",
  });

  console.log("=== Deployment Alert via Slack ===");
  const deploySlack = new DeploymentAlert(slackChannel, "production");
  await deploySlack.send("#deployments", "v2.4.1 deployed to production — 0 errors in first 5 min", {
    version: "2.4.1",
    deployedBy: "ci/cd-pipeline",
  });

  console.log("=== Multi-channel Critical Alert ===");
  const multiCritical = new MultiChannelAlert(
    (ch) => new CriticalAlert(ch),
    [emailChannel, smsChannel, slackChannel, pagerDutyChannel]
  );
  await multiCritical.send(
    "oncall@example.com",
    "Payment service response time exceeded 10s SLA",
    { service: "payment-api", p99_latency: "12400ms" }
  );
}

main().catch(console.error);
