/**
 * Abstract Factory Pattern — Cloud Infrastructure Provider
 *
 * Problem: An application needs to provision infrastructure (compute, storage,
 * queue) on different cloud providers (AWS, GCP, Azure). Code that creates
 * these resources must not be coupled to any specific provider, and all
 * resources from one provider must work together consistently.
 *
 * Solution: Define an abstract factory interface with a creation method for
 * each resource type. Each cloud provider implements the factory, ensuring
 * all created resources are compatible with each other.
 */

// ── Abstract Products ────────────────────────────────────────────────────────

interface ComputeInstance {
  readonly provider: string;
  readonly instanceType: string;
  start(): Promise<string>;
  stop(): Promise<void>;
  getStatus(): "running" | "stopped" | "pending";
}

interface ObjectStorage {
  readonly provider: string;
  upload(key: string, data: Buffer): Promise<string>;
  download(key: string): Promise<Buffer>;
  listObjects(prefix?: string): Promise<string[]>;
}

interface MessageQueue {
  readonly provider: string;
  publish(topic: string, message: unknown): Promise<string>;
  subscribe(topic: string, handler: (msg: unknown) => Promise<void>): () => void;
}

// ── Abstract Factory ─────────────────────────────────────────────────────────

interface CloudProviderFactory {
  readonly name: string;
  createCompute(instanceType: string): ComputeInstance;
  createStorage(bucketName: string): ObjectStorage;
  createQueue(region: string): MessageQueue;
}

// ── AWS Concrete Products ────────────────────────────────────────────────────

class EC2Instance implements ComputeInstance {
  readonly provider = "aws";
  private status: "running" | "stopped" | "pending" = "stopped";

  constructor(readonly instanceType: string) {}

  async start(): Promise<string> {
    this.status = "pending";
    await new Promise((r) => setTimeout(r, 20));
    this.status = "running";
    const instanceId = `i-${Math.random().toString(36).slice(2, 11)}`;
    console.log(`[AWS EC2] Started ${this.instanceType} instance: ${instanceId}`);
    return instanceId;
  }

  async stop(): Promise<void> {
    this.status = "stopped";
    console.log(`[AWS EC2] Stopped ${this.instanceType} instance`);
  }

  getStatus() {
    return this.status;
  }
}

class S3Storage implements ObjectStorage {
  readonly provider = "aws";
  private objects = new Map<string, Buffer>();

  constructor(private readonly bucket: string) {
    console.log(`[AWS S3] Created bucket: ${bucket}`);
  }

  async upload(key: string, data: Buffer): Promise<string> {
    this.objects.set(key, data);
    const url = `https://${this.bucket}.s3.amazonaws.com/${key}`;
    console.log(`[AWS S3] Uploaded s3://${this.bucket}/${key} (${data.length} bytes)`);
    return url;
  }

  async download(key: string): Promise<Buffer> {
    const data = this.objects.get(key);
    if (!data) throw new Error(`Object not found: ${key}`);
    return data;
  }

  async listObjects(prefix = ""): Promise<string[]> {
    return [...this.objects.keys()].filter((k) => k.startsWith(prefix));
  }
}

class SQSQueue implements MessageQueue {
  readonly provider = "aws";
  private handlers = new Map<string, Array<(msg: unknown) => Promise<void>>>();

  constructor(private readonly region: string) {
    console.log(`[AWS SQS] Queue initialized in ${region}`);
  }

  async publish(topic: string, message: unknown): Promise<string> {
    const messageId = `msg_${Math.random().toString(36).slice(2, 9)}`;
    console.log(`[AWS SQS] Published to ${topic}: ${JSON.stringify(message)}`);
    // Deliver to in-process subscribers (simulating async delivery)
    const topicHandlers = this.handlers.get(topic) ?? [];
    await Promise.all(topicHandlers.map((h) => h(message)));
    return messageId;
  }

  subscribe(topic: string, handler: (msg: unknown) => Promise<void>): () => void {
    const handlers = this.handlers.get(topic) ?? [];
    handlers.push(handler);
    this.handlers.set(topic, handlers);
    // Return unsubscribe function
    return () => {
      const current = this.handlers.get(topic) ?? [];
      this.handlers.set(
        topic,
        current.filter((h) => h !== handler)
      );
    };
  }
}

// ── GCP Concrete Products ────────────────────────────────────────────────────

class GCEInstance implements ComputeInstance {
  readonly provider = "gcp";
  private status: "running" | "stopped" | "pending" = "stopped";

  constructor(readonly instanceType: string) {}

  async start(): Promise<string> {
    this.status = "running";
    const instanceName = `gce-${Math.random().toString(36).slice(2, 9)}`;
    console.log(`[GCP GCE] Started ${this.instanceType} instance: ${instanceName}`);
    return instanceName;
  }

  async stop(): Promise<void> {
    this.status = "stopped";
    console.log(`[GCP GCE] Stopped ${this.instanceType} instance`);
  }

  getStatus() {
    return this.status;
  }
}

class GCSStorage implements ObjectStorage {
  readonly provider = "gcp";
  private objects = new Map<string, Buffer>();

  constructor(private readonly bucket: string) {
    console.log(`[GCP GCS] Created bucket: ${bucket}`);
  }

  async upload(key: string, data: Buffer): Promise<string> {
    this.objects.set(key, data);
    const url = `https://storage.googleapis.com/${this.bucket}/${key}`;
    console.log(`[GCP GCS] Uploaded gs://${this.bucket}/${key} (${data.length} bytes)`);
    return url;
  }

  async download(key: string): Promise<Buffer> {
    const data = this.objects.get(key);
    if (!data) throw new Error(`Object not found: ${key}`);
    return data;
  }

  async listObjects(prefix = ""): Promise<string[]> {
    return [...this.objects.keys()].filter((k) => k.startsWith(prefix));
  }
}

class PubSubQueue implements MessageQueue {
  readonly provider = "gcp";
  private handlers = new Map<string, Array<(msg: unknown) => Promise<void>>>();

  constructor(private readonly region: string) {
    console.log(`[GCP Pub/Sub] Queue initialized in ${region}`);
  }

  async publish(topic: string, message: unknown): Promise<string> {
    const messageId = `projects/my-project/topics/${topic}/messages/${Date.now()}`;
    console.log(`[GCP Pub/Sub] Published to ${topic}: ${JSON.stringify(message)}`);
    const topicHandlers = this.handlers.get(topic) ?? [];
    await Promise.all(topicHandlers.map((h) => h(message)));
    return messageId;
  }

  subscribe(topic: string, handler: (msg: unknown) => Promise<void>): () => void {
    const handlers = this.handlers.get(topic) ?? [];
    handlers.push(handler);
    this.handlers.set(topic, handlers);
    return () => {
      const current = this.handlers.get(topic) ?? [];
      this.handlers.set(
        topic,
        current.filter((h) => h !== handler)
      );
    };
  }
}

// ── Concrete Factories ───────────────────────────────────────────────────────

class AWSFactory implements CloudProviderFactory {
  readonly name = "AWS";

  createCompute(instanceType: string): ComputeInstance {
    return new EC2Instance(instanceType);
  }

  createStorage(bucketName: string): ObjectStorage {
    return new S3Storage(bucketName);
  }

  createQueue(region: string): MessageQueue {
    return new SQSQueue(region);
  }
}

class GCPFactory implements CloudProviderFactory {
  readonly name = "GCP";

  createCompute(instanceType: string): ComputeInstance {
    return new GCEInstance(instanceType);
  }

  createStorage(bucketName: string): ObjectStorage {
    return new GCSStorage(bucketName);
  }

  createQueue(region: string): MessageQueue {
    return new PubSubQueue(region);
  }
}

// ── Application code — depends only on interfaces ───────────────────────────

async function runDataPipeline(factory: CloudProviderFactory): Promise<void> {
  console.log(`\n=== Running pipeline on ${factory.name} ===`);

  const compute = factory.createCompute("c5.xlarge");
  const storage = factory.createStorage("my-pipeline-data");
  const queue = factory.createQueue("us-east-1");

  // Subscribe to job-complete events before starting
  const unsubscribe = queue.subscribe("job-complete", async (msg) => {
    console.log(`[Pipeline] Job complete event received:`, msg);
  });

  // Start compute
  const instanceId = await compute.start();

  // Upload input data
  const inputData = Buffer.from(JSON.stringify({ batchId: "batch-001", records: 1000 }));
  const url = await storage.upload("input/batch-001.json", inputData);

  // Publish job start event
  await queue.publish("job-complete", {
    instanceId,
    inputUrl: url,
    status: "completed",
    recordsProcessed: 1000,
  });

  // List objects
  const objects = await storage.listObjects("input/");
  console.log(`[Pipeline] Objects in storage: ${objects.join(", ")}`);

  await compute.stop();
  unsubscribe();
}

async function main() {
  // The same pipeline code runs on any cloud — just swap the factory
  await runDataPipeline(new AWSFactory());
  await runDataPipeline(new GCPFactory());
}

main().catch(console.error);
