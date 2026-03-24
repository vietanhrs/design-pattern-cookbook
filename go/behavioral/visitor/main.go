package main

import (
	"fmt"
	"strings"
)

// Visitor Pattern
// Scenario: Infrastructure-as-Code (IaC) AST — multiple analysis passes
// Problem: An IaC configuration is represented as a tree of typed nodes
// (Server, Database, LoadBalancer, VPC). We need multiple independent analysis
// passes: cost estimation, security audit, compliance check, and documentation
// generation. Adding each analysis directly to the node structs would bloat them
// and couple unrelated concerns. Adding a new analysis should not touch nodes.
//
// Go approach: The Visitor interface has one Visit* method per node type. Each
// node implements Accept(Visitor). New analyses are new types that implement
// Visitor — zero changes to node code. Go's lack of method overloading means
// we use distinct method names (VisitServer, VisitDatabase …) rather than
// overloaded visit(). A double-dispatch helper avoids type-switch in callers.

// ---------- Infrastructure nodes ----------

type Server struct {
	Name     string
	CPU      int    // cores
	MemoryGB int
	Region   string
	OS       string
}

type Database struct {
	Name        string
	Engine      string // postgres, mysql, redis
	StorageGB   int
	Replicas    int
	Encrypted   bool
	PublicAccess bool
}

type LoadBalancer struct {
	Name      string
	Algorithm string // round-robin, least-conn, ip-hash
	TLSEnabled bool
	Backends  []*Server
}

type VPC struct {
	Name      string
	CIDRBlock string
	Resources []Infrastructure // mixed children
}

// ---------- Infrastructure interface ----------

// Infrastructure is the element interface — every node accepts a visitor.
type Infrastructure interface {
	Accept(v Visitor)
	NodeName() string
}

func (s *Server) NodeName() string       { return "Server:" + s.Name }
func (d *Database) NodeName() string     { return "Database:" + d.Name }
func (l *LoadBalancer) NodeName() string { return "LoadBalancer:" + l.Name }
func (v *VPC) NodeName() string          { return "VPC:" + v.Name }

func (s *Server) Accept(v Visitor)       { v.VisitServer(s) }
func (d *Database) Accept(v Visitor)     { v.VisitDatabase(d) }
func (l *LoadBalancer) Accept(v Visitor) { v.VisitLoadBalancer(l) }
func (vpc *VPC) Accept(v Visitor) {
	v.VisitVPC(vpc)
	for _, r := range vpc.Resources {
		r.Accept(v)
	}
}

// ---------- Visitor interface ----------

type Visitor interface {
	VisitServer(s *Server)
	VisitDatabase(d *Database)
	VisitLoadBalancer(l *LoadBalancer)
	VisitVPC(v *VPC)
}

// ---------- Concrete Visitors ----------

// CostEstimator calculates monthly infrastructure cost.
type CostEstimator struct {
	total    float64
	breakdown []string
}

func (c *CostEstimator) VisitServer(s *Server) {
	cost := float64(s.CPU)*15.0 + float64(s.MemoryGB)*5.0
	c.total += cost
	c.breakdown = append(c.breakdown, fmt.Sprintf("  Server %-20s $%.2f/mo (cpu:%d mem:%dGB)",
		s.Name, cost, s.CPU, s.MemoryGB))
}

func (c *CostEstimator) VisitDatabase(d *Database) {
	base := float64(d.StorageGB) * 0.10
	if d.Replicas > 0 {
		base *= float64(1 + d.Replicas)
	}
	if d.Encrypted {
		base *= 1.05
	}
	c.total += base
	c.breakdown = append(c.breakdown, fmt.Sprintf("  Database %-18s $%.2f/mo (storage:%dGB replicas:%d encrypted:%v)",
		d.Name, base, d.StorageGB, d.Replicas, d.Encrypted))
}

func (c *CostEstimator) VisitLoadBalancer(l *LoadBalancer) {
	cost := 20.0 + float64(len(l.Backends))*2.0
	c.total += cost
	c.breakdown = append(c.breakdown, fmt.Sprintf("  LB %-24s $%.2f/mo (backends:%d tls:%v)",
		l.Name, cost, len(l.Backends), l.TLSEnabled))
}

func (c *CostEstimator) VisitVPC(_ *VPC) {} // VPC itself has no direct cost

func (c *CostEstimator) Report() {
	fmt.Println("=== Cost Estimate ===")
	for _, line := range c.breakdown {
		fmt.Println(line)
	}
	fmt.Printf("  Total: $%.2f/month\n", c.total)
}

// SecurityAuditor flags security issues.
type SecurityAuditor struct {
	issues []string
}

func (a *SecurityAuditor) issue(node, msg string) {
	a.issues = append(a.issues, fmt.Sprintf("  [%s] %s", node, msg))
}

func (a *SecurityAuditor) VisitServer(s *Server) {
	if s.OS == "centos6" || s.OS == "ubuntu14" {
		a.issue(s.NodeName(), "EOL operating system — update immediately")
	}
}

func (a *SecurityAuditor) VisitDatabase(d *Database) {
	if !d.Encrypted {
		a.issue(d.NodeName(), "CRITICAL: encryption at rest disabled")
	}
	if d.PublicAccess {
		a.issue(d.NodeName(), "HIGH: database is publicly accessible")
	}
	if d.Replicas == 0 {
		a.issue(d.NodeName(), "MEDIUM: no read replicas (single point of failure)")
	}
}

func (a *SecurityAuditor) VisitLoadBalancer(l *LoadBalancer) {
	if !l.TLSEnabled {
		a.issue(l.NodeName(), "HIGH: TLS disabled on load balancer (plaintext traffic)")
	}
}

func (a *SecurityAuditor) VisitVPC(v *VPC) {
	if v.CIDRBlock == "0.0.0.0/0" {
		a.issue(v.NodeName(), "CRITICAL: VPC CIDR is open to all traffic")
	}
}

func (a *SecurityAuditor) Report() {
	if len(a.issues) == 0 {
		fmt.Println("=== Security Audit: No issues found ===")
		return
	}
	fmt.Printf("=== Security Audit: %d issue(s) ===\n", len(a.issues))
	for _, i := range a.issues {
		fmt.Println(i)
	}
}

// DocGenerator produces a Markdown infrastructure inventory.
type DocGenerator struct {
	lines []string
	depth int
}

func (g *DocGenerator) indent() string { return strings.Repeat("  ", g.depth) }

func (g *DocGenerator) VisitServer(s *Server) {
	g.lines = append(g.lines,
		fmt.Sprintf("%s- **Server** `%s` — %d CPU / %d GB RAM (%s, %s)",
			g.indent(), s.Name, s.CPU, s.MemoryGB, s.OS, s.Region))
}

func (g *DocGenerator) VisitDatabase(d *Database) {
	encrypted := "unencrypted"
	if d.Encrypted {
		encrypted = "encrypted"
	}
	g.lines = append(g.lines,
		fmt.Sprintf("%s- **Database** `%s` — %s, %d GB, %d replica(s), %s",
			g.indent(), d.Name, d.Engine, d.StorageGB, d.Replicas, encrypted))
}

func (g *DocGenerator) VisitLoadBalancer(l *LoadBalancer) {
	tls := "no-TLS"
	if l.TLSEnabled {
		tls = "TLS"
	}
	g.lines = append(g.lines,
		fmt.Sprintf("%s- **LoadBalancer** `%s` — %s, %s, %d backend(s)",
			g.indent(), l.Name, l.Algorithm, tls, len(l.Backends)))
}

func (g *DocGenerator) VisitVPC(v *VPC) {
	g.lines = append(g.lines,
		fmt.Sprintf("%s## VPC: %s (%s)", g.indent(), v.Name, v.CIDRBlock))
	g.depth++
}

func (g *DocGenerator) Report() {
	fmt.Println("=== Infrastructure Documentation ===")
	for _, l := range g.lines {
		fmt.Println(l)
	}
}

// ---------- main ----------

func main() {
	fmt.Println("=== Visitor Pattern: IaC Multi-Pass Analysis ===\n")

	// Build the infrastructure tree.
	web1 := &Server{Name: "web-01", CPU: 4, MemoryGB: 8, Region: "us-east-1", OS: "ubuntu22"}
	web2 := &Server{Name: "web-02", CPU: 4, MemoryGB: 8, Region: "us-east-1", OS: "centos6"} // EOL
	appServer := &Server{Name: "app-01", CPU: 8, MemoryGB: 32, Region: "us-east-1", OS: "ubuntu22"}

	primaryDB := &Database{
		Name: "primary-pg", Engine: "postgres", StorageGB: 500,
		Replicas: 2, Encrypted: true, PublicAccess: false,
	}
	cacheDB := &Database{
		Name: "cache-redis", Engine: "redis", StorageGB: 50,
		Replicas: 0, Encrypted: false, PublicAccess: false, // missing encryption
	}
	legacyDB := &Database{
		Name: "legacy-mysql", Engine: "mysql", StorageGB: 200,
		Replicas: 0, Encrypted: false, PublicAccess: true, // public!
	}

	lb := &LoadBalancer{
		Name:       "web-lb",
		Algorithm:  "round-robin",
		TLSEnabled: false, // insecure
		Backends:   []*Server{web1, web2},
	}

	vpc := &VPC{
		Name:      "prod-vpc",
		CIDRBlock: "10.0.0.0/16",
		Resources: []Infrastructure{lb, appServer, primaryDB, cacheDB, legacyDB},
	}

	// Run each visitor over the same tree.
	cost := &CostEstimator{}
	vpc.Accept(cost)
	fmt.Println()
	cost.Report()

	fmt.Println()
	audit := &SecurityAuditor{}
	vpc.Accept(audit)
	audit.Report()

	fmt.Println()
	docs := &DocGenerator{}
	vpc.Accept(docs)
	docs.Report()
}
