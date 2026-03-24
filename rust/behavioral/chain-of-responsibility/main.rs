// Chain of Responsibility — Support Ticket Escalation System
//
// Problem: A support system receives tickets of varying severity. Simple issues
// should be handled by Level 1 agents; complex ones escalate to L2, then L3
// engineering, then C-suite for critical incidents.
//
// Rust angle: Instead of a linked list of handlers (which would require
// Rc/RefCell or unsafe in Rust due to ownership), we use a Vec of handlers
// with index-based traversal, or recursive Box<dyn Handler> chains. Both are
// shown here. The functional approach (iter().find_map()) is idiomatic Rust.

use std::collections::HashMap;

// ── Ticket model ──────────────────────────────────────────────────────────────

#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord)]
pub enum Severity {
    Low,        // UI bug, typo, how-to question
    Medium,     // Feature not working, workaround available
    High,       // Service degraded, multiple users affected
    Critical,   // Service down, data loss risk, security breach
}

impl std::fmt::Display for Severity {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Severity::Low      => write!(f, "LOW"),
            Severity::Medium   => write!(f, "MEDIUM"),
            Severity::High     => write!(f, "HIGH"),
            Severity::Critical => write!(f, "CRITICAL"),
        }
    }
}

#[derive(Debug, Clone)]
pub struct SupportTicket {
    pub id: u32,
    pub title: String,
    pub description: String,
    pub severity: Severity,
    pub customer_tier: CustomerTier,
    pub requires_technical_expertise: bool,
    pub tags: Vec<String>,
}

#[derive(Debug, Clone, PartialEq)]
pub enum CustomerTier { Free, Pro, Enterprise }

impl SupportTicket {
    pub fn new(id: u32, title: &str, severity: Severity, tier: CustomerTier) -> Self {
        SupportTicket {
            id,
            title: title.to_string(),
            description: String::new(),
            severity,
            customer_tier: tier,
            requires_technical_expertise: false,
            tags: Vec::new(),
        }
    }

    pub fn technical(mut self) -> Self { self.requires_technical_expertise = true; self }
    pub fn with_tags(mut self, tags: &[&str]) -> Self {
        self.tags = tags.iter().map(|t| t.to_string()).collect(); self
    }
}

#[derive(Debug, Clone)]
pub struct Resolution {
    pub handled_by: String,
    pub response: String,
    pub escalated: bool,
}

// ── Handler trait ─────────────────────────────────────────────────────────────
// Returns Option<Resolution>: Some if handled, None to pass up the chain.

pub trait SupportHandler {
    fn name(&self) -> &str;
    fn can_handle(&self, ticket: &SupportTicket) -> bool;
    fn handle(&self, ticket: &SupportTicket) -> Resolution;
}

// ── Concrete Handlers ─────────────────────────────────────────────────────────

/// Level 1: Front-line support — handles low severity, standard issues
pub struct Level1Support {
    name: String,
    knowledge_base: HashMap<String, String>,
}

impl Level1Support {
    pub fn new(agent_name: &str) -> Self {
        let mut kb = HashMap::new();
        kb.insert("password".into(), "Visit /forgot-password to reset your password.".into());
        kb.insert("billing".into(), "Check /billing for invoice history and payment methods.".into());
        kb.insert("feature".into(), "Feature requests can be submitted at /feedback.".into());
        kb.insert("slow".into(), "Clear your browser cache and cookies, then retry.".into());

        Level1Support { name: agent_name.to_string(), knowledge_base: kb }
    }

    fn find_kb_answer(&self, ticket: &SupportTicket) -> Option<String> {
        let text = format!("{} {}", ticket.title, ticket.description).to_lowercase();
        self.knowledge_base.iter()
            .find(|(keyword, _)| text.contains(keyword.as_str()))
            .map(|(_, answer)| answer.clone())
    }
}

impl SupportHandler for Level1Support {
    fn name(&self) -> &str { &self.name }

    fn can_handle(&self, ticket: &SupportTicket) -> bool {
        ticket.severity == Severity::Low && !ticket.requires_technical_expertise
    }

    fn handle(&self, ticket: &SupportTicket) -> Resolution {
        let response = self.find_kb_answer(ticket)
            .unwrap_or_else(|| "Thank you for contacting support. We'll look into this shortly.".into());

        Resolution {
            handled_by: self.name.clone(),
            response,
            escalated: false,
        }
    }
}

/// Level 2: Technical support — handles medium severity and technical issues
pub struct Level2Support {
    name: String,
    specializations: Vec<String>,
}

impl Level2Support {
    pub fn new(agent_name: &str, specializations: &[&str]) -> Self {
        Level2Support {
            name: agent_name.to_string(),
            specializations: specializations.iter().map(|s| s.to_string()).collect(),
        }
    }
}

impl SupportHandler for Level2Support {
    fn name(&self) -> &str { &self.name }

    fn can_handle(&self, ticket: &SupportTicket) -> bool {
        matches!(ticket.severity, Severity::Low | Severity::Medium)
            || ticket.requires_technical_expertise
    }

    fn handle(&self, ticket: &SupportTicket) -> Resolution {
        let expertise = self.specializations.join(", ");
        Resolution {
            handled_by: self.name.clone(),
            response: format!(
                "Technical investigation initiated by {} (specializes in {}). \
                 Will run diagnostics and follow up within 2 hours.",
                self.name, expertise
            ),
            escalated: false,
        }
    }
}

/// Level 3: Engineering — handles complex technical issues and bugs
pub struct Level3Engineering {
    team: String,
    oncall_engineer: String,
}

impl Level3Engineering {
    pub fn new(team: &str, oncall: &str) -> Self {
        Level3Engineering { team: team.to_string(), oncall_engineer: oncall.to_string() }
    }
}

impl SupportHandler for Level3Engineering {
    fn name(&self) -> &str { &self.team }

    fn can_handle(&self, ticket: &SupportTicket) -> bool {
        matches!(ticket.severity, Severity::Low | Severity::Medium | Severity::High)
    }

    fn handle(&self, ticket: &SupportTicket) -> Resolution {
        Resolution {
            handled_by: format!("{} (on-call: {})", self.team, self.oncall_engineer),
            response: format!(
                "Incident #TKT-{} assigned to {} engineering team. \
                 On-call engineer {} paged. Root cause analysis in progress. \
                 Status page updated at status.company.com.",
                ticket.id, self.team, self.oncall_engineer
            ),
            escalated: false,
        }
    }
}

/// C-Suite: Critical incident management
pub struct CriticalIncidentManager {
    vp_name: String,
    war_room_channel: String,
}

impl CriticalIncidentManager {
    pub fn new(vp: &str, channel: &str) -> Self {
        CriticalIncidentManager { vp_name: vp.to_string(), war_room_channel: channel.to_string() }
    }
}

impl SupportHandler for CriticalIncidentManager {
    fn name(&self) -> &str { &self.vp_name }

    fn can_handle(&self, _: &SupportTicket) -> bool { true } // handles everything

    fn handle(&self, ticket: &SupportTicket) -> Resolution {
        Resolution {
            handled_by: format!("EXEC: {}", self.vp_name),
            response: format!(
                "CRITICAL INCIDENT DECLARED. {} engaged. War room: {}. \
                 All hands on deck. Customer comms team alerted. \
                 Incident commander assigned for TKT-{}.",
                self.vp_name, self.war_room_channel, ticket.id
            ),
            escalated: true,
        }
    }
}

// ── The Chain ─────────────────────────────────────────────────────────────────
// Uses Vec<Box<dyn SupportHandler>> — simpler than recursive Box ownership.
// Iterates through handlers; first one that can_handle() gets the ticket.

pub struct SupportChain {
    handlers: Vec<Box<dyn SupportHandler>>,
}

impl SupportChain {
    pub fn new() -> Self {
        SupportChain { handlers: Vec::new() }
    }

    pub fn add_handler(mut self, handler: Box<dyn SupportHandler>) -> Self {
        self.handlers.push(handler);
        self
    }

    pub fn process(&self, ticket: &SupportTicket) -> Resolution {
        println!("\n  Ticket #{}: \"{}\" [{}]", ticket.id, ticket.title, ticket.severity);
        print!("  Chain traversal: ");

        for (i, handler) in self.handlers.iter().enumerate() {
            if handler.can_handle(ticket) {
                println!("→ {} (HANDLED)", handler.name());
                return handler.handle(ticket);
            } else {
                print!("{} → ", handler.name());
            }
        }

        // No handler could take it (shouldn't happen with CriticalIncidentManager at end)
        Resolution {
            handled_by: "UNHANDLED".into(),
            response: "Ticket could not be routed.".into(),
            escalated: false,
        }
    }
}

fn main() {
    println!("=== Chain of Responsibility: Support Escalation ===\n");

    let chain = SupportChain::new()
        .add_handler(Box::new(Level1Support::new("Alice (L1)")))
        .add_handler(Box::new(Level2Support::new("Bob (L2 Tech)", &["database", "API", "networking"])))
        .add_handler(Box::new(Level3Engineering::new("Platform Engineering", "carol@company.com")))
        .add_handler(Box::new(CriticalIncidentManager::new("VP Engineering", "#war-room-general")));

    let tickets = vec![
        SupportTicket::new(1001, "How to reset my password", Severity::Low, CustomerTier::Free)
            .with_tags(&["account", "password"]),

        SupportTicket::new(1002, "API returning 500 errors", Severity::Medium, CustomerTier::Pro)
            .technical(),

        SupportTicket::new(1003, "Reports page crashes on load", Severity::Medium, CustomerTier::Enterprise),

        SupportTicket::new(1004, "Database replication lag 45s", Severity::High, CustomerTier::Enterprise)
            .technical().with_tags(&["database", "replication"]),

        SupportTicket::new(1005, "Payment processing DOWN — production", Severity::Critical, CustomerTier::Enterprise)
            .technical().with_tags(&["payments", "production", "outage"]),

        SupportTicket::new(1006, "Cannot see billing invoices", Severity::Low, CustomerTier::Free)
            .with_tags(&["billing"]),
    ];

    for ticket in &tickets {
        let resolution = chain.process(ticket);
        println!("  Handled by: {}", resolution.handled_by);
        println!("  Response  : {}", resolution.response);
        if resolution.escalated {
            println!("  *** EXECUTIVE ESCALATION ***");
        }
    }
}
