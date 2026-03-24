"""
Template Method Pattern — ETL Data Pipeline
============================================
Intent: Define the skeleton of an algorithm in a base class, deferring some
steps to subclasses. Template Method lets subclasses redefine certain steps
without changing the algorithm's structure.

Real-world scenario: A data ETL (Extract-Transform-Load) pipeline framework
where the overall process is fixed (extract → validate → transform → load →
notify), but each pipeline implementation customises individual steps.
Pipelines: CSV-to-PostgreSQL, JSON API-to-Data Warehouse, Parquet-to-S3.

Pythonic notes:
- ABC with @abstractmethod for mandatory override steps
- Non-abstract "hook" methods with default no-ops for optional override
- @final from typing prevents accidental override of the template method itself
- __init_subclass__ can enforce that subclasses provide a NAME class attribute
- Contrast with Strategy: Template Method uses inheritance; Strategy uses composition.
  Template Method is better when multiple steps share implementation; Strategy
  when the entire algorithm is interchangeable.
- Python's contextlib.contextmanager provides a functional Template Method for
  setup/teardown scenarios (shown at end)
"""
from __future__ import annotations

import csv
import io
import json
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, final


# ---------------------------------------------------------------------------
# Pipeline data models
# ---------------------------------------------------------------------------

@dataclass
class Record:
    data: dict[str, Any]
    source_id: str = ""
    errors: list[str] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        return len(self.errors) == 0


@dataclass
class PipelineReport:
    pipeline_name: str
    started_at: datetime
    finished_at: datetime | None = None
    records_extracted: int = 0
    records_valid: int = 0
    records_invalid: int = 0
    records_loaded: int = 0
    errors: list[str] = field(default_factory=list)

    @property
    def duration_ms(self) -> float:
        if self.finished_at is None:
            return 0.0
        return (self.finished_at - self.started_at).total_seconds() * 1000

    def __str__(self) -> str:
        return (
            f"Pipeline: {self.pipeline_name}\n"
            f"  Duration:  {self.duration_ms:.1f}ms\n"
            f"  Extracted: {self.records_extracted}\n"
            f"  Valid:     {self.records_valid}\n"
            f"  Invalid:   {self.records_invalid}\n"
            f"  Loaded:    {self.records_loaded}\n"
            f"  Errors:    {self.errors or 'none'}"
        )


# ---------------------------------------------------------------------------
# Abstract pipeline — the template
# ---------------------------------------------------------------------------

class ETLPipeline(ABC):
    """Base class defining the ETL algorithm skeleton.

    Subclasses must implement: extract(), transform(), load()
    Subclasses may override: validate(), on_invalid_record(), notify()
    The run() method is final — subclasses must NOT override it.
    """

    # Subclasses should provide a descriptive name
    NAME: str = "ETLPipeline"

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if not hasattr(cls, "NAME") or cls.NAME == "ETLPipeline":
            # Allow subclass to inherit but encourage setting NAME
            pass

    # ------------------------------------------------------------------
    # TEMPLATE METHOD — defines the invariant algorithm skeleton
    # ------------------------------------------------------------------

    @final
    def run(self) -> PipelineReport:
        """Execute the full ETL pipeline. This method is NOT overridable."""
        report = PipelineReport(pipeline_name=self.NAME, started_at=datetime.now())
        print(f"\n[{self.NAME}] Starting pipeline...")

        try:
            # 1. Pre-run hook (optional)
            self.before_run()

            # 2. Extract
            print(f"[{self.NAME}] Extracting...")
            raw_records = self.extract()
            report.records_extracted = len(raw_records)

            # 3. Validate (default: pass all; override for schema checks)
            print(f"[{self.NAME}] Validating {len(raw_records)} record(s)...")
            valid, invalid = self._split_by_validity(raw_records)
            report.records_valid = len(valid)
            report.records_invalid = len(invalid)
            for rec in invalid:
                self.on_invalid_record(rec, report)

            # 4. Transform
            print(f"[{self.NAME}] Transforming {len(valid)} valid record(s)...")
            transformed = [self.transform(rec) for rec in valid]

            # 5. Load
            print(f"[{self.NAME}] Loading {len(transformed)} record(s)...")
            loaded = self.load(transformed)
            report.records_loaded = loaded

            # 6. Post-run hook (optional)
            self.after_run(report)

            # 7. Notify (optional)
            self.notify(report)

        except Exception as exc:
            report.errors.append(f"Pipeline error: {exc}")
            print(f"[{self.NAME}] ERROR: {exc}")
            self.on_error(exc, report)

        finally:
            report.finished_at = datetime.now()

        print(f"[{self.NAME}] Finished. Loaded {report.records_loaded}/{report.records_extracted} records.")
        return report

    # ------------------------------------------------------------------
    # Abstract steps — subclasses MUST implement
    # ------------------------------------------------------------------

    @abstractmethod
    def extract(self) -> list[Record]:
        """Pull raw data from the source. Return list of Records."""
        ...

    @abstractmethod
    def transform(self, record: Record) -> Record:
        """Apply business transformations to a single valid record."""
        ...

    @abstractmethod
    def load(self, records: list[Record]) -> int:
        """Write transformed records to the destination. Return count loaded."""
        ...

    # ------------------------------------------------------------------
    # Hook methods — subclasses MAY override
    # ------------------------------------------------------------------

    def validate(self, record: Record) -> Record:
        """Validate a single record. Add to record.errors if invalid."""
        return record  # default: accept all

    def before_run(self) -> None:
        """Called before extract. Use for connection setup, auth, etc."""

    def after_run(self, report: PipelineReport) -> None:
        """Called after load, before notify. Use for cleanup."""

    def notify(self, report: PipelineReport) -> None:
        """Send pipeline completion notification (email, Slack, etc.)."""

    def on_invalid_record(self, record: Record, report: PipelineReport) -> None:
        """Called for each invalid record. Default: log error."""
        msg = f"Invalid record {record.source_id}: {record.errors}"
        report.errors.append(msg)
        print(f"  [WARN] {msg}")

    def on_error(self, exc: Exception, report: PipelineReport) -> None:
        """Called on pipeline-level exception. Default: log."""

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _split_by_validity(
        self, records: list[Record]
    ) -> tuple[list[Record], list[Record]]:
        valid, invalid = [], []
        for rec in records:
            validated = self.validate(rec)
            (invalid if validated.errors else valid).append(validated)
        return valid, invalid


# ---------------------------------------------------------------------------
# Concrete pipeline 1: CSV -> PostgreSQL (simulated)
# ---------------------------------------------------------------------------

_CSV_DATA = """\
id,name,email,age,department
1,Alice Johnson,alice@example.com,32,Engineering
2,Bob Smith,bob@example.com,abc,Marketing
3,Carol White,carol@example.com,28,Design
4,,dave@example.com,41,Engineering
5,Eve Davis,not-an-email,25,Sales
6,Frank Miller,frank@example.com,29,Engineering
"""

class CSVToPostgresPipeline(ETLPipeline):
    """Loads employee CSV data into a Postgres users table."""

    NAME = "CSV -> PostgreSQL"

    def __init__(self, csv_data: str, table: str = "employees") -> None:
        self._csv_data = csv_data
        self._table = table
        self._db: list[dict] = []  # simulated DB

    def before_run(self) -> None:
        print(f"  Opening connection to PostgreSQL (table: {self._table})")

    def extract(self) -> list[Record]:
        reader = csv.DictReader(io.StringIO(self._csv_data))
        return [Record(data=dict(row), source_id=row.get("id", "?")) for row in reader]

    def validate(self, record: Record) -> Record:
        d = record.data
        if not d.get("name", "").strip():
            record.errors.append("name is required")
        if "@" not in d.get("email", ""):
            record.errors.append("email is invalid")
        try:
            int(d.get("age", ""))
        except ValueError:
            record.errors.append(f"age must be an integer, got {d.get('age')!r}")
        return record

    def transform(self, record: Record) -> Record:
        d = record.data
        record.data = {
            "id":         int(d["id"]),
            "name":       d["name"].strip().title(),
            "email":      d["email"].lower().strip(),
            "age":        int(d["age"]),
            "department": d["department"].strip(),
        }
        return record

    def load(self, records: list[Record]) -> int:
        self._db.extend(r.data for r in records)
        for r in records:
            print(f"  INSERT INTO {self._table}: {r.data}")
        return len(records)

    def notify(self, report: PipelineReport) -> None:
        print(f"  [Notify] Slack: {self.NAME} loaded {report.records_loaded} rows "
              f"({report.records_invalid} rejected)")

    @property
    def loaded_records(self) -> list[dict]:
        return list(self._db)


# ---------------------------------------------------------------------------
# Concrete pipeline 2: JSON API -> Data Warehouse (simulated)
# ---------------------------------------------------------------------------

_FAKE_API_RESPONSE = [
    {"order_id": "ORD-001", "user_id": "u1", "total": 4999, "status": "completed", "ts": "2024-03-01"},
    {"order_id": "ORD-002", "user_id": "u2", "total": 1299, "status": "refunded",  "ts": "2024-03-02"},
    {"order_id": "ORD-003", "user_id": "u1", "total": 0,    "status": "completed", "ts": "2024-03-03"},
    {"order_id": "ORD-004", "user_id": "u3", "total": 8999, "status": "completed", "ts": "2024-03-03"},
]


class OrdersAPIToWarehousePipeline(ETLPipeline):
    """Fetches orders from a REST API and loads into a data warehouse."""

    NAME = "Orders API -> Data Warehouse"

    def __init__(self, min_order_value: int = 1) -> None:
        self._min_value = min_order_value
        self._warehouse: list[dict] = []

    def extract(self) -> list[Record]:
        # In production: requests.get(API_URL, headers=AUTH_HEADERS)
        print("  Fetching orders from REST API (simulated)...")
        return [Record(data=dict(row), source_id=row["order_id"]) for row in _FAKE_API_RESPONSE]

    def validate(self, record: Record) -> Record:
        if record.data.get("total", 0) < self._min_value:
            record.errors.append(f"order total {record.data['total']} < minimum {self._min_value}")
        return record

    def transform(self, record: Record) -> Record:
        d = record.data
        record.data = {
            "order_id":       d["order_id"],
            "user_id":        d["user_id"],
            "total_dollars":  d["total"] / 100,
            "status":         d["status"].upper(),
            "date":           d["ts"],
            "loaded_at":      datetime.now().isoformat(),
        }
        return record

    def load(self, records: list[Record]) -> int:
        self._warehouse.extend(r.data for r in records)
        for r in records:
            print(f"  WAREHOUSE INSERT: {r.data}")
        return len(records)

    def notify(self, report: PipelineReport) -> None:
        print(f"  [Notify] Email ops@company.com: {self.NAME} complete — "
              f"{report.records_loaded} orders ingested in {report.duration_ms:.0f}ms")


# ---------------------------------------------------------------------------
# Functional alternative: contextmanager as template method
# ---------------------------------------------------------------------------

from contextlib import contextmanager
from typing import Generator

@contextmanager
def timed_pipeline(name: str) -> Generator[dict, None, None]:
    """A functional 'template method' for timed operations.

    Usage:
        with timed_pipeline("my job") as ctx:
            ctx["result"] = do_work()
        # teardown runs automatically
    """
    start = time.perf_counter()
    ctx: dict = {}
    print(f"[{name}] Starting...")
    try:
        yield ctx
    except Exception as exc:
        ctx["error"] = str(exc)
        raise
    finally:
        elapsed = (time.perf_counter() - start) * 1000
        status = "ERROR" if "error" in ctx else "OK"
        print(f"[{name}] {status} in {elapsed:.1f}ms")


# ---------------------------------------------------------------------------
# Demo
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("=== Template Method Pattern: ETL Data Pipeline ===")

    # Pipeline 1: CSV
    csv_pipeline = CSVToPostgresPipeline(_CSV_DATA)
    report1 = csv_pipeline.run()
    print(f"\n{report1}")

    # Pipeline 2: JSON API
    api_pipeline = OrdersAPIToWarehousePipeline(min_order_value=100)
    report2 = api_pipeline.run()
    print(f"\n{report2}")

    # Functional template method
    print("\n--- Functional template method (contextmanager) ---")
    with timed_pipeline("batch-aggregation") as ctx:
        # Simulate work
        ctx["rows_processed"] = sum(range(10000))
    print(f"  Result: {ctx}")
