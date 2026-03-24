"""
Abstract Factory Pattern — Cloud Infrastructure Provisioner
===========================================================
Intent: Provide an interface for creating families of related objects
without specifying their concrete classes.

Real-world scenario: A cloud infrastructure tool that provisions resources
(compute, storage, networking) across different cloud providers (AWS, GCP, Azure).
Switching providers swaps the entire family of related resource objects.

Pythonic notes:
- Protocol-based structural subtyping as an alternative to ABC
- dataclasses for value objects (resource specs)
- Match/case for provider routing
"""
from __future__ import annotations

import abc
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable


# ---------------------------------------------------------------------------
# Abstract products (using Protocol for structural subtyping)
# ---------------------------------------------------------------------------

@dataclass
class ResourceSpec:
    name: str
    region: str
    tags: dict[str, str] = field(default_factory=dict)


@runtime_checkable
class ComputeInstance(Protocol):
    """Abstract product: a cloud VM."""

    def launch(self, spec: ResourceSpec) -> str: ...
    def terminate(self, instance_id: str) -> bool: ...
    def get_pricing(self) -> float: ...  # hourly USD


@runtime_checkable
class ObjectStorage(Protocol):
    """Abstract product: a cloud blob storage bucket."""

    def create_bucket(self, spec: ResourceSpec) -> str: ...
    def upload(self, bucket_id: str, key: str, data: bytes) -> str: ...
    def get_pricing(self) -> float: ...  # per GB/month USD


@runtime_checkable
class ManagedDatabase(Protocol):
    """Abstract product: a cloud managed database."""

    def provision(self, spec: ResourceSpec, engine: str, version: str) -> str: ...
    def get_connection_string(self, db_id: str) -> str: ...
    def get_pricing(self) -> float: ...  # hourly USD


# ---------------------------------------------------------------------------
# AWS concrete products
# ---------------------------------------------------------------------------

class AWSEC2Instance:
    """AWS EC2 compute instance."""

    def launch(self, spec: ResourceSpec) -> str:
        instance_id = f"i-{hash(spec.name) % 0xFFFFFFFF:08x}"
        print(f"  [AWS EC2] Launching {spec.name} in {spec.region} → {instance_id}")
        return instance_id

    def terminate(self, instance_id: str) -> bool:
        print(f"  [AWS EC2] Terminating {instance_id}")
        return True

    def get_pricing(self) -> float:
        return 0.096  # t3.medium on-demand


class AWSS3Bucket:
    """AWS S3 object storage."""

    def create_bucket(self, spec: ResourceSpec) -> str:
        bucket_id = f"{spec.name}-{spec.region}-s3"
        print(f"  [AWS S3] Creating bucket {bucket_id}")
        return bucket_id

    def upload(self, bucket_id: str, key: str, data: bytes) -> str:
        url = f"s3://{bucket_id}/{key}"
        print(f"  [AWS S3] Uploaded {len(data)} bytes → {url}")
        return url

    def get_pricing(self) -> float:
        return 0.023  # per GB/month


class AWSRDSDatabase:
    """AWS RDS managed database."""

    def provision(self, spec: ResourceSpec, engine: str, version: str) -> str:
        db_id = f"{spec.name}-rds"
        print(f"  [AWS RDS] Provisioning {engine} {version} → {db_id} in {spec.region}")
        return db_id

    def get_connection_string(self, db_id: str) -> str:
        return f"postgresql://admin:***@{db_id}.cluster.us-east-1.rds.amazonaws.com:5432/db"

    def get_pricing(self) -> float:
        return 0.115  # db.t3.medium


# ---------------------------------------------------------------------------
# GCP concrete products
# ---------------------------------------------------------------------------

class GCPComputeEngineInstance:
    """GCP Compute Engine VM."""

    def launch(self, spec: ResourceSpec) -> str:
        instance_id = f"projects/my-proj/zones/{spec.region}/instances/{spec.name}"
        print(f"  [GCP CE] Launching {spec.name} in {spec.region} → {spec.name}")
        return instance_id

    def terminate(self, instance_id: str) -> bool:
        print(f"  [GCP CE] Deleting instance {instance_id.split('/')[-1]}")
        return True

    def get_pricing(self) -> float:
        return 0.076  # n2-standard-2


class GCPCloudStorage:
    """GCP Cloud Storage bucket."""

    def create_bucket(self, spec: ResourceSpec) -> str:
        bucket_id = f"gs://{spec.name}-{spec.region}"
        print(f"  [GCP GCS] Creating bucket {bucket_id}")
        return bucket_id

    def upload(self, bucket_id: str, key: str, data: bytes) -> str:
        url = f"{bucket_id}/{key}"
        print(f"  [GCP GCS] Uploaded {len(data)} bytes → {url}")
        return url

    def get_pricing(self) -> float:
        return 0.020  # per GB/month


class GCPCloudSQL:
    """GCP Cloud SQL managed database."""

    def provision(self, spec: ResourceSpec, engine: str, version: str) -> str:
        db_id = f"{spec.name}-cloudsql"
        print(f"  [GCP SQL] Provisioning {engine} {version} → {db_id} in {spec.region}")
        return db_id

    def get_connection_string(self, db_id: str) -> str:
        return f"postgresql://admin:***@/db?host=/cloudsql/my-proj:{db_id}"

    def get_pricing(self) -> float:
        return 0.105  # db-n1-standard-2


# ---------------------------------------------------------------------------
# Abstract factory
# ---------------------------------------------------------------------------

class CloudProviderFactory(abc.ABC):
    """Abstract factory: creates a family of cloud resources."""

    @abc.abstractmethod
    def create_compute(self) -> ComputeInstance: ...

    @abc.abstractmethod
    def create_storage(self) -> ObjectStorage: ...

    @abc.abstractmethod
    def create_database(self) -> ManagedDatabase: ...

    @property
    @abc.abstractmethod
    def provider_name(self) -> str: ...


class AWSFactory(CloudProviderFactory):
    provider_name = "AWS"

    def create_compute(self) -> ComputeInstance:
        return AWSEC2Instance()

    def create_storage(self) -> ObjectStorage:
        return AWSS3Bucket()

    def create_database(self) -> ManagedDatabase:
        return AWSRDSDatabase()


class GCPFactory(CloudProviderFactory):
    provider_name = "GCP"

    def create_compute(self) -> ComputeInstance:
        return GCPComputeEngineInstance()

    def create_storage(self) -> ObjectStorage:
        return GCPCloudStorage()

    def create_database(self) -> ManagedDatabase:
        return GCPCloudSQL()


def get_factory(provider: str) -> CloudProviderFactory:
    """Factory selector using match/case (Python 3.10+)."""
    match provider.lower():
        case "aws":
            return AWSFactory()
        case "gcp":
            return GCPFactory()
        case _:
            raise ValueError(f"Unknown provider: {provider!r}. Choose 'aws' or 'gcp'.")


# ---------------------------------------------------------------------------
# Client: provisions a full application stack
# ---------------------------------------------------------------------------

def provision_application_stack(factory: CloudProviderFactory, app_name: str, region: str) -> None:
    """Provisions compute + storage + database using whatever provider the factory represents.

    The client code never imports AWS or GCP classes directly —
    the factory abstracts all provider-specific details.
    """
    print(f"\nProvisioning '{app_name}' on {factory.provider_name} in {region}:")
    print("-" * 55)

    compute = factory.create_compute()
    storage = factory.create_storage()
    database = factory.create_database()

    # Provision resources
    spec = ResourceSpec(name=app_name, region=region, tags={"env": "production"})
    instance_id = compute.launch(spec)
    bucket_id = storage.create_bucket(spec)
    db_id = database.provision(spec, engine="postgresql", version="15")

    # Upload config to storage
    config_data = b'{"app": "myapp", "env": "production"}'
    storage.upload(bucket_id, "config/app.json", config_data)

    # Report costs
    hourly = compute.get_pricing() + database.get_pricing()
    monthly_storage = storage.get_pricing() * 100  # assume 100 GB
    print(f"\n  Estimated cost: ${hourly:.3f}/hr compute+db, ${monthly_storage:.2f}/mo storage")
    print(f"  DB connection: {database.get_connection_string(db_id)[:60]}...")


if __name__ == "__main__":
    print("=== Abstract Factory Pattern: Cloud Infrastructure Provisioner ===")

    for provider in ("aws", "gcp"):
        factory = get_factory(provider)
        provision_application_stack(factory, app_name="ecommerce-api", region="us-east1")

    # Protocol check — verifies structural subtyping at runtime
    print("\n--- Protocol conformance check ---")
    aws_compute = AWSEC2Instance()
    print(f"AWSEC2Instance satisfies ComputeInstance protocol: {isinstance(aws_compute, ComputeInstance)}")
