package main

import (
	"fmt"
	"strings"
	"time"
)

// Bridge Pattern
// Scenario: Report delivery system
// Problem: Reports can be formatted in multiple ways (PDF, HTML, CSV) and delivered
// through multiple channels (Email, Slack, S3). Without the Bridge, you'd need a
// class for every combination: PDFEmailReport, HTMLSlackReport, CSVEmailReport ...
// That's M×N classes for M formats and N channels.
//
// Go approach: Separate the "what" (Renderer) from the "how" (Deliverer).
// Report holds a reference to both abstractions. New formats or channels are
// independent extensions — the combinations grow linearly (M+N), not M×N.

// ---------- Implementor hierarchy: Deliverer ----------

// DeliveryResult describes the outcome of a delivery attempt.
type DeliveryResult struct {
	Channel   string
	Target    string
	Success   bool
	Reference string // e.g., message ID, S3 key, receipt
}

func (r DeliveryResult) String() string {
	if r.Success {
		return fmt.Sprintf("[%s -> %s] OK (ref: %s)", r.Channel, r.Target, r.Reference)
	}
	return fmt.Sprintf("[%s -> %s] FAILED", r.Channel, r.Target)
}

// Deliverer is the implementor interface.
type Deliverer interface {
	Deliver(content, subject, target string) (DeliveryResult, error)
	ChannelName() string
}

// EmailDeliverer sends content as an email attachment.
type EmailDeliverer struct {
	smtpHost string
	from     string
}

func (e *EmailDeliverer) Deliver(content, subject, to string) (DeliveryResult, error) {
	msgID := fmt.Sprintf("msg-%d@%s", time.Now().UnixNano()%10000, e.smtpHost)
	fmt.Printf("  [Email] %s -> %s | Subject: %s | %d bytes\n",
		e.from, to, subject, len(content))
	return DeliveryResult{Channel: "email", Target: to, Success: true, Reference: msgID}, nil
}
func (e *EmailDeliverer) ChannelName() string { return "email" }

// SlackDeliverer posts content as a Slack message.
type SlackDeliverer struct {
	webhookURL string
}

func (s *SlackDeliverer) Deliver(content, subject, channel string) (DeliveryResult, error) {
	// Slack messages are limited in length; truncate for display.
	preview := content
	if len(preview) > 80 {
		preview = preview[:77] + "..."
	}
	ts := fmt.Sprintf("%d.%04d", time.Now().Unix(), time.Now().UnixNano()%10000)
	fmt.Printf("  [Slack] #%s | *%s*: %s\n", channel, subject, preview)
	return DeliveryResult{Channel: "slack", Target: channel, Success: true, Reference: ts}, nil
}
func (s *SlackDeliverer) ChannelName() string { return "slack" }

// S3Deliverer uploads content to an S3 bucket as an object.
type S3Deliverer struct {
	bucket string
	region string
}

func (s *S3Deliverer) Deliver(content, subject, prefix string) (DeliveryResult, error) {
	key := fmt.Sprintf("%s/%s-%d.rpt", prefix, subject, time.Now().Unix())
	key = strings.ReplaceAll(strings.ToLower(key), " ", "-")
	url := fmt.Sprintf("s3://%s/%s", s.bucket, key)
	fmt.Printf("  [S3] Uploading %d bytes -> %s\n", len(content), url)
	return DeliveryResult{Channel: "s3", Target: url, Success: true, Reference: key}, nil
}
func (s *S3Deliverer) ChannelName() string { return "s3" }

// ---------- Abstraction hierarchy: Renderer ----------

// ReportData is the domain data to be rendered.
type ReportData struct {
	Title   string
	Period  string
	Metrics map[string]float64
	Rows    [][]string
}

// Renderer is the abstraction — it owns a Deliverer (the bridge).
type Renderer interface {
	Render(data ReportData) string
	FormatName() string
}

// HTMLRenderer produces an HTML report body.
type HTMLRenderer struct{}

func (r *HTMLRenderer) Render(data ReportData) string {
	var sb strings.Builder
	sb.WriteString(fmt.Sprintf("<html><body><h1>%s</h1><p>Period: %s</p>", data.Title, data.Period))
	sb.WriteString("<table border='1'><tr>")
	if len(data.Rows) > 0 {
		for _, cell := range data.Rows[0] {
			sb.WriteString("<th>" + cell + "</th>")
		}
		sb.WriteString("</tr>")
		for _, row := range data.Rows[1:] {
			sb.WriteString("<tr>")
			for _, cell := range row {
				sb.WriteString("<td>" + cell + "</td>")
			}
			sb.WriteString("</tr>")
		}
	}
	sb.WriteString("</table></body></html>")
	return sb.String()
}
func (r *HTMLRenderer) FormatName() string { return "HTML" }

// CSVRenderer produces a comma-separated report.
type CSVRenderer struct{}

func (r *CSVRenderer) Render(data ReportData) string {
	var sb strings.Builder
	sb.WriteString(fmt.Sprintf("# %s | Period: %s\n", data.Title, data.Period))
	for _, row := range data.Rows {
		sb.WriteString(strings.Join(row, ",") + "\n")
	}
	return sb.String()
}
func (r *CSVRenderer) FormatName() string { return "CSV" }

// MarkdownRenderer produces a Markdown report (great for Slack / GitHub).
type MarkdownRenderer struct{}

func (r *MarkdownRenderer) Render(data ReportData) string {
	var sb strings.Builder
	sb.WriteString(fmt.Sprintf("# %s\n**Period:** %s\n\n", data.Title, data.Period))
	if len(data.Rows) > 0 {
		// Header row
		sb.WriteString("| " + strings.Join(data.Rows[0], " | ") + " |\n")
		sb.WriteString("|" + strings.Repeat("---|", len(data.Rows[0])) + "\n")
		for _, row := range data.Rows[1:] {
			sb.WriteString("| " + strings.Join(row, " | ") + " |\n")
		}
	}
	return sb.String()
}
func (r *MarkdownRenderer) FormatName() string { return "Markdown" }

// ---------- Bridge: Report combines Renderer + Deliverer ----------

// Report is the refined abstraction. It bridges a renderer and a deliverer.
// Neither side knows about the other's concrete type.
type Report struct {
	renderer  Renderer
	deliverer Deliverer
}

func NewReport(renderer Renderer, deliverer Deliverer) *Report {
	return &Report{renderer: renderer, deliverer: deliverer}
}

// Generate renders the data and delivers it in one step.
func (r *Report) Generate(data ReportData, target string) error {
	content := r.renderer.Render(data)
	subject := fmt.Sprintf("%s [%s]", data.Title, data.Period)
	result, err := r.deliverer.Deliver(content, subject, target)
	if err != nil {
		return fmt.Errorf("delivery failed: %w", err)
	}
	fmt.Printf("  Result: %s\n", result)
	return nil
}

func (r *Report) Describe() string {
	return fmt.Sprintf("Report(%s -> %s)", r.renderer.FormatName(), r.deliverer.ChannelName())
}

func main() {
	data := ReportData{
		Title:  "Monthly Sales Report",
		Period: "2024-03",
		Metrics: map[string]float64{
			"revenue": 128450.50,
			"orders":  3214,
		},
		Rows: [][]string{
			{"Region", "Revenue", "Orders", "AOV"},
			{"US East", "$48,200", "1,204", "$40.03"},
			{"US West", "$39,100", "980", "$39.90"},
			{"Europe", "$41,150", "1,030", "$39.95"},
		},
	}

	// ---------- Configure renderers ----------
	htmlRenderer := &HTMLRenderer{}
	csvRenderer := &CSVRenderer{}
	mdRenderer := &MarkdownRenderer{}

	// ---------- Configure deliverers ----------
	emailDel := &EmailDeliverer{smtpHost: "smtp.company.com", from: "reports@company.com"}
	slackDel := &SlackDeliverer{webhookURL: "https://hooks.slack.com/..."}
	s3Del := &S3Deliverer{bucket: "company-reports", region: "us-east-1"}

	// ---------- Mix and match without M×N classes ----------
	configs := []struct {
		report *Report
		target string
	}{
		{NewReport(htmlRenderer, emailDel), "cfo@company.com"},
		{NewReport(csvRenderer, s3Del), "reports/sales"},
		{NewReport(mdRenderer, slackDel), "analytics-team"},
		{NewReport(csvRenderer, emailDel), "data-team@company.com"},
		{NewReport(htmlRenderer, s3Del), "reports/html"},
	}

	fmt.Println("=== Report Generation (Bridge Pattern) ===\n")
	for _, cfg := range configs {
		fmt.Printf("%s\n", cfg.report.Describe())
		if err := cfg.report.Generate(data, cfg.target); err != nil {
			fmt.Println("  error:", err)
		}
		fmt.Println()
	}

	fmt.Printf("Covered %d renderer×deliverer combinations using only %d renderer + %d deliverer types\n",
		len(configs), 3, 3)
}
