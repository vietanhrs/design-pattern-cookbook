/**
 * Factory Method Pattern — Notification Service
 *
 * Problem: An application must send notifications via Email, SMS, and Push,
 * but the sending logic varies per channel. Callers shouldn't need to know
 * which concrete class to instantiate.
 *
 * Solution: Define an interface for creating a notification object, but let
 * subclasses (or factory functions) decide which class to instantiate.
 * The "factory method" is `createNotifier()`.
 */

// ── Product interface ────────────────────────────────────────────────────────

interface Notification {
  readonly channel: string;
  send(recipient: string, subject: string, body: string): Promise<void>;
  formatMessage(subject: string, body: string): string;
}

// ── Concrete products ────────────────────────────────────────────────────────

class EmailNotification implements Notification {
  readonly channel = "email";

  formatMessage(subject: string, body: string): string {
    return `Subject: ${subject}\n\n${body}\n\n---\nSent via email notification service`;
  }

  async send(recipient: string, subject: string, body: string): Promise<void> {
    const message = this.formatMessage(subject, body);
    console.log(`[Email] → ${recipient}\n${message}\n`);
    // Real impl: await emailClient.send({ to: recipient, subject, html: body })
  }
}

class SmsNotification implements Notification {
  readonly channel = "sms";
  // SMS has a 160-char limit — enforce it in formatting
  private readonly MAX_LENGTH = 160;

  formatMessage(subject: string, body: string): string {
    const full = `${subject}: ${body}`;
    return full.length > this.MAX_LENGTH ? full.slice(0, this.MAX_LENGTH - 3) + "..." : full;
  }

  async send(recipient: string, subject: string, body: string): Promise<void> {
    const message = this.formatMessage(subject, body);
    console.log(`[SMS] → ${recipient}: "${message}"\n`);
    // Real impl: await twilioClient.messages.create({ to: recipient, body: message })
  }
}

class PushNotification implements Notification {
  readonly channel = "push";

  formatMessage(subject: string, body: string): string {
    // Push notifications typically show a short preview
    return JSON.stringify({ title: subject, body: body.slice(0, 100), badge: 1 });
  }

  async send(recipient: string, subject: string, body: string): Promise<void> {
    const payload = this.formatMessage(subject, body);
    console.log(`[Push] → device:${recipient} payload: ${payload}\n`);
    // Real impl: await fcm.send({ token: recipient, notification: { title, body } })
  }
}

class SlackNotification implements Notification {
  readonly channel = "slack";

  constructor(private readonly webhookChannel: string = "#general") {}

  formatMessage(subject: string, body: string): string {
    return `*${subject}*\n${body}`;
  }

  async send(recipient: string, subject: string, body: string): Promise<void> {
    const message = this.formatMessage(subject, body);
    console.log(`[Slack] → ${this.webhookChannel} (mentioning @${recipient}): ${message}\n`);
  }
}

// ── Creator (abstract base with factory method) ──────────────────────────────

abstract class NotificationService {
  // This IS the factory method — subclasses override it
  abstract createNotifier(): Notification;

  // Template: common orchestration logic lives here, not in subclasses
  async notify(recipient: string, subject: string, body: string): Promise<void> {
    const notifier = this.createNotifier();
    console.log(`[NotificationService] Dispatching via ${notifier.channel}`);
    await notifier.send(recipient, subject, body);
  }

  async notifyBatch(
    recipients: string[],
    subject: string,
    body: string
  ): Promise<PromiseSettledResult<void>[]> {
    return Promise.allSettled(recipients.map((r) => this.notify(r, subject, body)));
  }
}

// ── Concrete creators ────────────────────────────────────────────────────────

class EmailNotificationService extends NotificationService {
  createNotifier(): Notification {
    return new EmailNotification();
  }
}

class SmsNotificationService extends NotificationService {
  createNotifier(): Notification {
    return new SmsNotification();
  }
}

class PushNotificationService extends NotificationService {
  createNotifier(): Notification {
    return new PushNotification();
  }
}

class SlackNotificationService extends NotificationService {
  constructor(private readonly channel: string) {
    super();
  }

  createNotifier(): Notification {
    return new SlackNotification(this.channel);
  }
}

// ── Factory function variant (functional style, also valid) ──────────────────

type NotificationChannel = "email" | "sms" | "push" | "slack";

function createNotificationService(
  channel: NotificationChannel,
  options?: { slackChannel?: string }
): NotificationService {
  switch (channel) {
    case "email":
      return new EmailNotificationService();
    case "sms":
      return new SmsNotificationService();
    case "push":
      return new PushNotificationService();
    case "slack":
      return new SlackNotificationService(options?.slackChannel ?? "#general");
    default:
      // TypeScript exhaustiveness check — this line is unreachable
      channel satisfies never;
      throw new Error(`Unknown channel: ${channel}`);
  }
}

// ── Demo ─────────────────────────────────────────────────────────────────────

async function main() {
  const subject = "Order Confirmed";
  const body = "Your order #12345 has been confirmed. Expected delivery: 3-5 business days.";

  // Using concrete services directly
  const emailService = new EmailNotificationService();
  await emailService.notify("alice@example.com", subject, body);

  // Using the factory function — decouples creation from usage
  const channels: NotificationChannel[] = ["sms", "push", "slack"];
  for (const channel of channels) {
    const service = createNotificationService(channel, { slackChannel: "#orders" });
    const recipient = channel === "slack" ? "alice" : "+15551234567";
    await service.notify(recipient, subject, body);
  }

  // Batch notifications via SMS
  const smsService = createNotificationService("sms");
  const results = await smsService.notifyBatch(
    ["+15550001111", "+15550002222", "+15550003333"],
    "Flash Sale",
    "50% off everything for the next 2 hours!"
  );
  console.log(`[Batch] ${results.filter((r) => r.status === "fulfilled").length} sent successfully`);
}

main().catch(console.error);
