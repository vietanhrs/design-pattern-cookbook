"""
Singleton Pattern — Configuration Manager
==========================================
Intent: Ensure a class has only one instance and provide a global access point.

Real-world scenario: Application configuration loaded from environment/files.
Multiple modules need access to the same config without re-reading it each time.

Pythonic notes:
- Use __new__ for the classic approach, or a module-level instance (simplest)
- Metaclass approach shown here for the most robust implementation
- Thread-safe via threading.Lock
- Python modules themselves are singletons — often the best approach
"""
from __future__ import annotations

import os
import threading
from dataclasses import dataclass, field
from typing import Any


class SingletonMeta(type):
    """Thread-safe Singleton metaclass.

    Using a metaclass means any class with metaclass=SingletonMeta
    automatically becomes a singleton — no per-class boilerplate.
    """

    _instances: dict[type, Any] = {}
    _lock: threading.Lock = threading.Lock()

    def __call__(cls, *args: Any, **kwargs: Any) -> Any:
        # Double-checked locking pattern to avoid lock overhead after first creation
        if cls not in cls._instances:
            with cls._lock:
                if cls not in cls._instances:
                    instance = super().__call__(*args, **kwargs)
                    cls._instances[cls] = instance
        return cls._instances[cls]


@dataclass
class DatabaseConfig:
    host: str
    port: int
    name: str
    pool_size: int


class AppConfig(metaclass=SingletonMeta):
    """Application-wide configuration singleton.

    Reads from environment variables on first instantiation.
    All subsequent instantiations return the same object.
    """

    def __init__(self) -> None:
        # Guard: __init__ runs each time __call__ is invoked even if instance exists,
        # so skip re-initialization if already set up.
        if hasattr(self, "_initialized"):
            return
        self._initialized = True
        self._config: dict[str, Any] = {}
        self._load_defaults()
        self._load_from_env()

    def _load_defaults(self) -> None:
        self._config = {
            "debug": False,
            "log_level": "INFO",
            "database": DatabaseConfig(
                host="localhost",
                port=5432,
                name="myapp",
                pool_size=10,
            ),
            "cache_ttl_seconds": 300,
            "feature_flags": {
                "new_checkout": False,
                "ai_recommendations": True,
            },
        }

    def _load_from_env(self) -> None:
        if db_host := os.environ.get("DB_HOST"):
            self._config["database"].host = db_host
        if log_level := os.environ.get("LOG_LEVEL"):
            self._config["log_level"] = log_level
        if debug := os.environ.get("DEBUG"):
            self._config["debug"] = debug.lower() in ("1", "true", "yes")

    def get(self, key: str, default: Any = None) -> Any:
        return self._config.get(key, default)

    def set(self, key: str, value: Any) -> None:
        """Runtime config override — useful for tests."""
        self._config[key] = value

    @property
    def db(self) -> DatabaseConfig:
        return self._config["database"]

    @property
    def debug(self) -> bool:
        return self._config["debug"]

    def __repr__(self) -> str:
        return (
            f"AppConfig(debug={self.debug}, log_level={self.get('log_level')}, "
            f"db={self.db.host}:{self.db.port}/{self.db.name})"
        )


# ---------------------------------------------------------------------------
# Alternative: module-level singleton (often the most Pythonic approach)
# ---------------------------------------------------------------------------
# Just put the instance at module level — Python caches module imports,
# so `from config import config` always returns the same object.
#   config = AppConfig()   # in a config.py module
# ---------------------------------------------------------------------------


if __name__ == "__main__":
    print("=== Singleton Pattern: Application Configuration ===\n")

    # First "instantiation" creates the object
    config1 = AppConfig()
    print(f"config1 id: {id(config1)}")
    print(f"config1: {config1}")

    # Second "instantiation" returns the same object
    config2 = AppConfig()
    print(f"\nconfig2 id: {id(config2)}")
    print(f"Same object? {config1 is config2}")  # True

    # Mutation is shared across all references
    config1.set("log_level", "DEBUG")
    print(f"\nconfig2.get('log_level') after config1 mutation: {config2.get('log_level')}")

    # Thread safety demo
    print("\n--- Thread-safety test ---")
    instances: list[AppConfig] = []

    def get_instance() -> None:
        instances.append(AppConfig())

    threads = [threading.Thread(target=get_instance) for _ in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    unique_ids = {id(i) for i in instances}
    print(f"Threads spawned: 10, Unique instances created: {len(unique_ids)}")
    print(f"All threads got same instance: {len(unique_ids) == 1}")

    print("\n--- Feature flags ---")
    flags = config1.get("feature_flags", {})
    for flag, enabled in flags.items():
        status = "ON" if enabled else "OFF"
        print(f"  {flag}: {status}")
