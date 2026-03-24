// Bridge Pattern — Notification System
//
// Problem: A platform needs to send notifications (urgent alerts, scheduled
// digests, promotional messages) over multiple channels (email, SMS, push).
// Without Bridge, you'd need UrgentEmailNotification, UrgentSmsNotification,
// etc. — a class explosion of M×N types for M notification types × N channels.
//
// Bridge separates the "what to notify" (abstraction) from "how to deliver"
// (implementation), letting each vary independently.
//
// Rust angle: The implementation side is a Box<dyn NotificationChannel> stored
// inside the abstraction struct. This is composition over inheritance — Rust's
// natural design style. The abstraction can be swapped at runtime by providing
// a different channel.

use std::collections::HashMap;

// ── Implementation side: Notification Channels ───────────────────────────────

#[derive(Debug, Clone)]
pub struct Message {
    pub subject: String,
    pub body: String,
    pub recipient: String,
    pub priority: MessagePriority,
    pub metadata: HashMap<String, String>,
}

#[derive(Debug, Clone, PartialEq)]
pub enum MessagePriority {
    Low,
    Normal,
    High,
    Critical,
}

#[derive(Debug)]
pub struct DeliveryResult {
    pub channel: String,
    pub delivery_id: String,
    pub success: bool,
}

// The "Implementation" trait in Bridge terminology
pub trait NotificationChannel: Send + Sync {
    fn channel_name(&self) -> &str;
    fn send(&self, msg: &Message) -> Result<DeliveryResult, String>;
    fn supports_rich_content(&self) -> bool;
    fn max_body_length(&self) -> usize;
}

// ── Concrete Implementations ──────────────────────────────────────────────────

pub struct EmailChannel {
    smtp_host: String,
    from_address: String,
}

impl EmailChannel {
    pub fn new(smtp_host: &str, from: &str) -> Self {
        EmailChannel { smtp_host: smtp_host.to_string(), from_address: from.to_string() }
    }
}

impl NotificationChannel for EmailChannel {
    fn channel_name(&self) -> &str { "Email" }

    fn send(&self, msg: &Message) -> Result<DeliveryResult, String> {
        let body = if msg.body.len() > self.max_body_length() {
            format!("{}...", &msg.body[..self.max_body_length()])
        } else {
            msg.body.clone()
        };
        println!(
            "[Email/{}] SMTP {} -> {}\n  Subject: {}\n  Body: {}",
            self.smtp_host, self.from_address, msg.recipient, msg.subject, body
        );
        Ok(DeliveryResult {
            channel: "email".into(),
            delivery_id: format!("em-{}", &msg.subject[..5.min(msg.subject.len())]),
            success: true,
        })
    }

    fn supports_rich_content(&self) -> bool { true }
    fn max_body_length(&self) -> usize { 100_000 }
}

pub struct SmsChannel {
    provider: String,
    sender_number: String,
}

impl SmsChannel {
    pub fn new(provider: &str, sender: &str) -> Self {
        SmsChannel { provider: provider.to_string(), sender_number: sender.to_string() }
    }
}

impl NotificationChannel for SmsChannel {
    fn channel_name(&self) -> &str { "SMS" }

    fn send(&self, msg: &Message) -> Result<DeliveryResult, String> {
        // SMS: no subject, body truncated to 160 chars
        let truncated: String = msg.body.chars().take(160).collect();
        println!(
            "[SMS/{}] {} -> {}: \"{}\"",
            self.provider, self.sender_number, msg.recipient, truncated
        );
        Ok(DeliveryResult {
            channel: "sms".into(),
            delivery_id: format!("sms-{:x}", msg.recipient.len()),
            success: true,
        })
    }

    fn supports_rich_content(&self) -> bool { false }
    fn max_body_length(&self) -> usize { 160 }
}

pub struct PushNotificationChannel {
    apns_cert: String,
    fcm_server_key: String,
}

impl PushNotificationChannel {
    pub fn new(apns_cert: &str, fcm_key: &str) -> Self {
        PushNotificationChannel {
            apns_cert: apns_cert.to_string(),
            fcm_server_key: fcm_key.to_string(),
        }
    }
}

impl NotificationChannel for PushNotificationChannel {
    fn channel_name(&self) -> &str { "Push" }

    fn send(&self, msg: &Message) -> Result<DeliveryResult, String> {
        let title: String = msg.subject.chars().take(50).collect();
        let body: String = msg.body.chars().take(256).collect();
        println!(
            "[Push] APNs/FCM -> device:{}\n  Title: {}\n  Body:  {}",
            msg.recipient, title, body
        );
        Ok(DeliveryResult {
            channel: "push".into(),
            delivery_id: format!("push-{}", msg.recipient),
            success: true,
        })
    }

    fn supports_rich_content(&self) -> bool { true }
    fn max_body_length(&self) -> usize { 256 }
}

pub struct SlackChannel {
    webhook_url: String,
    workspace: String,
}

impl SlackChannel {
    pub fn new(webhook: &str, workspace: &str) -> Self {
        SlackChannel { webhook_url: webhook.to_string(), workspace: workspace.to_string() }
    }
}

impl NotificationChannel for SlackChannel {
    fn channel_name(&self) -> &str { "Slack" }

    fn send(&self, msg: &Message) -> Result<DeliveryResult, String> {
        println!(
            "[Slack/{}] POST {} -> #{}\n  *{}*\n  {}",
            self.workspace, self.webhook_url, msg.recipient, msg.subject, msg.body
        );
        Ok(DeliveryResult {
            channel: "slack".into(),
            delivery_id: format!("slack-{}", &self.workspace),
            success: true,
        })
    }

    fn supports_rich_content(&self) -> bool { true }
    fn max_body_length(&self) -> usize { 40_000 }
}

// ── Abstraction side: Notification Senders ───────────────────────────────────
// Each sender type composes a channel (the implementation). The senders add
// their own behavior on top of plain channel delivery.

pub struct UrgentNotifier {
    channel: Box<dyn NotificationChannel>,  // Bridge: holds the implementation
    escalation_contacts: Vec<String>,
}

impl UrgentNotifier {
    pub fn new(channel: Box<dyn NotificationChannel>, escalation: Vec<&str>) -> Self {
        UrgentNotifier {
            channel,
            escalation_contacts: escalation.iter().map(|s| s.to_string()).collect(),
        }
    }

    pub fn alert(&self, title: &str, details: &str, primary_recipient: &str) {
        println!("\n[URGENT] Sending critical alert via {}...", self.channel.channel_name());

        let msg = Message {
            subject: format!("[URGENT] {}", title),
            body: format!("CRITICAL ALERT\n\n{}\n\nImmediate action required.", details),
            recipient: primary_recipient.to_string(),
            priority: MessagePriority::Critical,
            metadata: HashMap::new(),
        };

        match self.channel.send(&msg) {
            Ok(r) => println!("[URGENT] Primary delivered. ID: {}", r.delivery_id),
            Err(e) => println!("[URGENT] Primary failed: {}", e),
        }

        // Escalate to additional contacts
        for contact in &self.escalation_contacts {
            let escalation_msg = Message {
                subject: msg.subject.clone(),
                body: format!("[ESCALATION] {}", msg.body),
                recipient: contact.clone(),
                priority: MessagePriority::Critical,
                metadata: HashMap::new(),
            };
            let _ = self.channel.send(&escalation_msg);
        }
    }
}

pub struct DigestNotifier {
    channel: Box<dyn NotificationChannel>,
    schedule: String,
}

impl DigestNotifier {
    pub fn new(channel: Box<dyn NotificationChannel>, schedule: &str) -> Self {
        DigestNotifier { channel, schedule: schedule.to_string() }
    }

    pub fn send_digest(&self, recipient: &str, items: &[(&str, &str)]) {
        println!("\n[Digest] Sending {} digest via {}...", self.schedule, self.channel.channel_name());

        let body = if self.channel.supports_rich_content() {
            items.iter()
                .map(|(title, summary)| format!("• {}: {}", title, summary))
                .collect::<Vec<_>>().join("\n")
        } else {
            // Plain text for SMS
            items.iter()
                .map(|(title, _)| title.to_string())
                .collect::<Vec<_>>().join(", ")
        };

        let msg = Message {
            subject: format!("{} Summary", self.schedule),
            body,
            recipient: recipient.to_string(),
            priority: MessagePriority::Normal,
            metadata: HashMap::new(),
        };

        match self.channel.send(&msg) {
            Ok(r) => println!("[Digest] Delivered. ID: {}", r.delivery_id),
            Err(e) => println!("[Digest] Failed: {}", e),
        }
    }
}

fn main() {
    println!("=== Bridge Pattern: Notification System ===\n");

    // Urgent alerts over different channels — same abstraction, swappable impl
    let email_channel = Box::new(EmailChannel::new("smtp.company.com", "alerts@company.com"));
    let sms_channel   = Box::new(SmsChannel::new("Twilio", "+1-800-COMPANY"));

    let email_alerter = UrgentNotifier::new(email_channel, vec!["oncall@company.com"]);
    let sms_alerter   = UrgentNotifier::new(sms_channel,   vec!["+1-555-0100"]);

    email_alerter.alert(
        "Database Replication Lag",
        "Primary replica is 45 seconds behind. Risk of data loss.",
        "dba-team@company.com",
    );

    sms_alerter.alert(
        "Disk 90% Full",
        "prod-db-02 disk at 90% capacity",
        "+1-555-9876",
    );

    // Digest notifiers — email supports rich content, SMS gets condensed version
    let digest_items = &[
        ("New users", "1,234 signups today"),
        ("Revenue", "$45,678 processed"),
        ("Errors", "3 P1 issues resolved"),
    ];

    let email_digest = DigestNotifier::new(
        Box::new(EmailChannel::new("smtp.company.com", "digest@company.com")),
        "Daily",
    );
    let sms_digest = DigestNotifier::new(
        Box::new(SmsChannel::new("Twilio", "+1-800-COMPANY")),
        "Daily",
    );
    let slack_digest = DigestNotifier::new(
        Box::new(SlackChannel::new("https://hooks.slack.com/T123/B456/xxx", "engineering")),
        "Daily",
    );

    email_digest.send_digest("ceo@company.com", digest_items);
    sms_digest.send_digest("+1-555-1234", digest_items);
    slack_digest.send_digest("ops-alerts", digest_items);

    println!("\n--- Channel capability summary ---");
    let channels: Vec<Box<dyn NotificationChannel>> = vec![
        Box::new(EmailChannel::new("", "")),
        Box::new(SmsChannel::new("", "")),
        Box::new(PushNotificationChannel::new("", "")),
        Box::new(SlackChannel::new("", "")),
    ];
    for ch in &channels {
        println!("{:<8} rich={} max_len={}", ch.channel_name(), ch.supports_rich_content(), ch.max_body_length());
    }
}
