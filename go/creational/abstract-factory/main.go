package main

import "fmt"

// Abstract Factory Pattern
// Scenario: Multi-cloud infrastructure provisioning (AWS / GCP)
// Problem: Your platform must create cloud resources — compute, storage, networking —
// that work consistently across multiple providers without coupling business logic
// to any specific SDK or provider API.
//
// Go approach: Define product interfaces; each provider implements them.
// The factory interface groups creation methods for a "family" of products.
// Client code depends only on interfaces — swapping providers is a one-line change.

// ---------- Product interfaces ----------

// Compute represents a virtual machine instance.
type Compute interface {
	Launch(name string) string
	InstanceType() string
}

// ObjectStorage represents a blob/object storage bucket.
type ObjectStorage interface {
	CreateBucket(name string) string
	Region() string
}

// VirtualNetwork represents a private network / VPC.
type VirtualNetwork interface {
	CreateVPC(cidr string) string
	Provider() string
}

// ---------- Abstract factory ----------

// CloudFactory creates a family of related cloud resources.
// All products from one factory are guaranteed to be compatible with each other.
type CloudFactory interface {
	NewCompute(size string) Compute
	NewStorage(tier string) ObjectStorage
	NewNetwork() VirtualNetwork
}

// ---------- AWS concrete products ----------

type awsEC2 struct{ instanceType string }

func (c *awsEC2) Launch(name string) string {
	return fmt.Sprintf("[AWS] EC2 instance '%s' launched (%s)", name, c.instanceType)
}
func (c *awsEC2) InstanceType() string { return "EC2:" + c.instanceType }

type awsS3 struct {
	storageClass string
	region       string
}

func (s *awsS3) CreateBucket(name string) string {
	return fmt.Sprintf("[AWS] S3 bucket '%s' created in %s (class: %s)", name, s.region, s.storageClass)
}
func (s *awsS3) Region() string { return s.region }

type awsVPC struct{}

func (n *awsVPC) CreateVPC(cidr string) string {
	return fmt.Sprintf("[AWS] VPC created with CIDR %s", cidr)
}
func (n *awsVPC) Provider() string { return "AWS" }

// ---------- AWS factory ----------

// AWSFactory creates AWS-flavored cloud resources.
type AWSFactory struct{ region string }

func NewAWSFactory(region string) *AWSFactory { return &AWSFactory{region: region} }

func (f *AWSFactory) NewCompute(size string) Compute {
	types := map[string]string{"small": "t3.micro", "medium": "m5.large", "large": "c5.4xlarge"}
	t, ok := types[size]
	if !ok {
		t = "t3.micro"
	}
	return &awsEC2{instanceType: t}
}

func (f *AWSFactory) NewStorage(tier string) ObjectStorage {
	classes := map[string]string{"hot": "STANDARD", "warm": "STANDARD_IA", "cold": "GLACIER"}
	sc, ok := classes[tier]
	if !ok {
		sc = "STANDARD"
	}
	return &awsS3{storageClass: sc, region: f.region}
}

func (f *AWSFactory) NewNetwork() VirtualNetwork { return &awsVPC{} }

// ---------- GCP concrete products ----------

type gcpVM struct{ machineType string }

func (c *gcpVM) Launch(name string) string {
	return fmt.Sprintf("[GCP] Compute Engine '%s' launched (%s)", name, c.machineType)
}
func (c *gcpVM) InstanceType() string { return "GCE:" + c.machineType }

type gcpGCS struct {
	storageClass string
	region       string
}

func (s *gcpGCS) CreateBucket(name string) string {
	return fmt.Sprintf("[GCP] Cloud Storage bucket '%s' created in %s (%s)", name, s.region, s.storageClass)
}
func (s *gcpGCS) Region() string { return s.region }

type gcpVPC struct{}

func (n *gcpVPC) CreateVPC(cidr string) string {
	return fmt.Sprintf("[GCP] VPC Network created with subnet CIDR %s", cidr)
}
func (n *gcpVPC) Provider() string { return "GCP" }

// ---------- GCP factory ----------

// GCPFactory creates GCP-flavored cloud resources.
type GCPFactory struct{ region string }

func NewGCPFactory(region string) *GCPFactory { return &GCPFactory{region: region} }

func (f *GCPFactory) NewCompute(size string) Compute {
	types := map[string]string{"small": "e2-micro", "medium": "n1-standard-2", "large": "c2-standard-8"}
	t, ok := types[size]
	if !ok {
		t = "e2-micro"
	}
	return &gcpVM{machineType: t}
}

func (f *GCPFactory) NewStorage(tier string) ObjectStorage {
	classes := map[string]string{"hot": "STANDARD", "warm": "NEARLINE", "cold": "COLDLINE"}
	sc, ok := classes[tier]
	if !ok {
		sc = "STANDARD"
	}
	return &gcpGCS{storageClass: sc, region: f.region}
}

func (f *GCPFactory) NewNetwork() VirtualNetwork { return &gcpVPC{} }

// ---------- Client code (provider-agnostic) ----------

// StackDeployer deploys a 3-tier app using whatever factory it receives.
// It never imports AWS or GCP packages — total decoupling from providers.
type StackDeployer struct {
	factory CloudFactory
}

func NewStackDeployer(f CloudFactory) *StackDeployer { return &StackDeployer{factory: f} }

func (d *StackDeployer) Deploy(appName string) {
	fmt.Printf("\n=== Deploying '%s' on %s ===\n", appName,
		d.factory.NewNetwork().Provider())

	net := d.factory.NewNetwork()
	fmt.Println(net.CreateVPC("10.0.0.0/16"))

	web := d.factory.NewCompute("medium")
	fmt.Println(web.Launch(appName + "-web"))
	fmt.Printf("  Type: %s\n", web.InstanceType())

	db := d.factory.NewCompute("large")
	fmt.Println(db.Launch(appName + "-db"))

	assets := d.factory.NewStorage("hot")
	fmt.Println(assets.CreateBucket(appName + "-assets"))
	fmt.Printf("  Region: %s\n", assets.Region())

	backups := d.factory.NewStorage("cold")
	fmt.Println(backups.CreateBucket(appName + "-backups"))
}

func main() {
	// Deploy the same app stack on AWS us-east-1
	awsDeploy := NewStackDeployer(NewAWSFactory("us-east-1"))
	awsDeploy.Deploy("myapp")

	// Deploy the exact same stack on GCP us-central1 — zero client code changes
	gcpDeploy := NewStackDeployer(NewGCPFactory("us-central1"))
	gcpDeploy.Deploy("myapp")

	// Key insight: adding Azure support means only writing AzureFactory.
	// StackDeployer never needs to change — Open/Closed Principle in action.
	fmt.Println("\nProvider switch: only the factory argument changes.")
}
