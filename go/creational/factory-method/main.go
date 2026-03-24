package main

import (
	"fmt"
	"strings"
	"time"
)

// Factory Method Pattern
// Scenario: Multi-channel notification system (Email / SMS / Slack / Webhook)
// Problem: Application logic knows *when* to notify, but should not know *how*
// each channel works. New channels should be addable without modifying existing code.
//
// Go approach: Go has no abstract classes, so the "Creator" is an interface with a
// factory method. Each channel type implements both the product (Notifier) interface
// and its own creation logic. A registry maps channel names to factory functions —
// a common Go idiom that avoids a large switch statement.

// ---------- Product interface ----------

// Notification carries the message data produced by senders.
type Notification struct {
	Channel   string
	Recipient string
	Subject   string
	Body      string
	SentAt    time.Time
}

func (n Notification) String() string {
	return fmt.Sprintf("[%s -> %s] %s: %q (sent %s)",
		n.Channel, n.Recipient, n.Subject, n.Body, n.SentAt.Format("15:04:05"))
}

// Notifier is the product interface. Every notification channel implements this.
type Notifier interface {
	Send(recipient, subject, body string) (Notification, error)
	ChannelName() string
}

// ---------- Concrete products ----------

// emailNotifier sends notifications via SMTP.
type emailNotifier struct {
	smtpHost string
	from     string
}

func (e *emailNotifier) Send(to, subject, body string) (Notification, error) {
	// Real implementation would dial smtpHost and send a MIME message.
	fmt.Printf("  [SMTP:%s] Sending email from %s to %s\n", e.smtpHost, e.from, to)
	return Notification{
		Channel: e.ChannelName(), Recipient: to,
		Subject: subject, Body: body, SentAt: time.Now(),
	}, nil
}
func (e *emailNotifier) ChannelName() string { return "email" }

// smsNotifier sends text messages via an SMS gateway.
type smsNotifier struct {
	apiKey  string
	fromNum string
}

func (s *smsNotifier) Send(to, subject, body string) (Notification, error) {
	// Truncate SMS to 160 chars; subject is prepended.
	msg := subject + ": " + body
	if len(msg) > 160 {
		msg = msg[:157] + "..."
	}
	fmt.Printf("  [SMS gateway] Sending to %s: %q\n", to, msg)
	return Notification{
		Channel: s.ChannelName(), Recipient: to,
		Subject: subject, Body: msg, SentAt: time.Now(),
	}, nil
}
func (s *smsNotifier) ChannelName() string { return "sms" }

// slackNotifier posts messages to a Slack workspace via webhook.
type slackNotifier struct {
	webhookURL string
	botName    string
}

func (sl *slackNotifier) Send(channel, subject, body string) (Notification, error) {
	payload := fmt.Sprintf(`{"text":"*%s*\n%s","username":"%s"}`, subject, body, sl.botName)
	fmt.Printf("  [Slack] POST %s => %s\n", sl.webhookURL, payload)
	return Notification{
		Channel: sl.ChannelName(), Recipient: channel,
		Subject: subject, Body: body, SentAt: time.Now(),
	}, nil
}
func (sl *slackNotifier) ChannelName() string { return "slack" }

// webhookNotifier fires an HTTP POST to an arbitrary URL.
type webhookNotifier struct {
	endpoint string
	secret   string
}

func (w *webhookNotifier) Send(target, subject, body string) (Notification, error) {
	fmt.Printf("  [Webhook] POST %s with HMAC signature (event: %s)\n", w.endpoint, subject)
	return Notification{
		Channel: w.ChannelName(), Recipient: target,
		Subject: subject, Body: body, SentAt: time.Now(),
	}, nil
}
func (w *webhookNotifier) ChannelName() string { return "webhook" }

// ---------- Factory method via registry ----------

// NotifierConfig holds runtime configuration loaded from env / config file.
type NotifierConfig struct {
	SMTPHost    string
	SMTPFrom    string
	SMTSAPIKey  string
	SMSSender   string
	SlackHook   string
	WebhookURL  string
	WebhookSec  string
}

// NotifierFactory is the factory function signature.
type NotifierFactory func(cfg NotifierConfig) Notifier

// registry maps channel names to their factory functions.
// Go idiom: a map of functions avoids a growing switch/case statement and
// makes it trivial to add new channels at runtime (e.g., from plugins).
var registry = map[string]NotifierFactory{
	"email": func(cfg NotifierConfig) Notifier {
		return &emailNotifier{smtpHost: cfg.SMTPHost, from: cfg.SMTPFrom}
	},
	"sms": func(cfg NotifierConfig) Notifier {
		return &smsNotifier{apiKey: cfg.SMTSAPIKey, fromNum: cfg.SMSSender}
	},
	"slack": func(cfg NotifierConfig) Notifier {
		return &slackNotifier{webhookURL: cfg.SlackHook, botName: "AlertBot"}
	},
	"webhook": func(cfg NotifierConfig) Notifier {
		return &webhookNotifier{endpoint: cfg.WebhookURL, secret: cfg.WebhookSec}
	},
}

// RegisterNotifier allows external packages to add new channels — Open/Closed.
func RegisterNotifier(channel string, factory NotifierFactory) {
	registry[strings.ToLower(channel)] = factory
}

// NewNotifier is the factory method. It resolves the channel name to a concrete
// implementation without exposing any constructors to the caller.
func NewNotifier(channel string, cfg NotifierConfig) (Notifier, error) {
	factory, ok := registry[strings.ToLower(channel)]
	if !ok {
		return nil, fmt.Errorf("unknown notification channel: %q (registered: %v)",
			channel, registeredChannels())
	}
	return factory(cfg), nil
}

func registeredChannels() []string {
	keys := make([]string, 0, len(registry))
	for k := range registry {
		keys = append(keys, k)
	}
	return keys
}

// ---------- Application service ----------

// AlertService sends alerts via configured channels without knowing their internals.
type AlertService struct {
	notifiers []Notifier
}

func NewAlertService(channels []string, cfg NotifierConfig) (*AlertService, error) {
	svc := &AlertService{}
	for _, ch := range channels {
		n, err := NewNotifier(ch, cfg)
		if err != nil {
			return nil, err
		}
		svc.notifiers = append(svc.notifiers, n)
	}
	return svc, nil
}

func (s *AlertService) Alert(recipient, subject, body string) {
	for _, n := range s.notifiers {
		note, err := n.Send(recipient, subject, body)
		if err != nil {
			fmt.Printf("  [%s] error: %v\n", n.ChannelName(), err)
			continue
		}
		fmt.Println("  Sent:", note)
	}
}

func main() {
	cfg := NotifierConfig{
		SMTPHost:   "smtp.company.com:587",
		SMTPFrom:   "alerts@company.com",
		SMTSAPIKey: "twilio-key-xxx",
		SMSSender:  "+15550001234",
		SlackHook:  "https://hooks.slack.com/services/T.../B.../xxx",
		WebhookURL: "https://monitoring.example.com/webhook",
		WebhookSec: "hmac-secret",
	}

	// ---------- Single channel ----------
	fmt.Println("=== Single SMS notifier ===")
	sms, _ := NewNotifier("sms", cfg)
	note, _ := sms.Send("+447700900123", "Disk Alert", "Disk usage exceeded 90% on prod-db-1")
	fmt.Println(" Logged:", note)

	// ---------- Multi-channel alert service ----------
	fmt.Println("\n=== Multi-channel alert (email + slack + webhook) ===")
	svc, err := NewAlertService([]string{"email", "slack", "webhook"}, cfg)
	if err != nil {
		fmt.Println("setup error:", err)
		return
	}
	svc.Alert("ops-team@company.com", "P0 Incident", "API error rate > 5% for 5 min")

	// ---------- Registering a new channel at runtime ----------
	fmt.Println("\n=== Registering custom PagerDuty channel ===")
	RegisterNotifier("pagerduty", func(_ NotifierConfig) Notifier {
		return &webhookNotifier{
			endpoint: "https://events.pagerduty.com/v2/enqueue",
			secret:   "pd-routing-key",
		}
	})
	pd, _ := NewNotifier("pagerduty", cfg)
	pd.Send("my-service", "SEV1", "Database primary is unreachable")

	// ---------- Error: unknown channel ----------
	_, err = NewNotifier("carrier-pigeon", cfg)
	fmt.Printf("\nExpected error: %v\n", err)
}
