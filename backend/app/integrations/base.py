"""Common integration adapter interface and registration mechanism.

All adapters implement the same contract and are independently testable.
Live network calls are opt-in; mock mode is the default for the demo environment.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

REGISTRY: dict[str, type[BaseAdapter]] = {}


def register_adapter(kind: str):
    def decorator(cls: type[BaseAdapter]) -> type[BaseAdapter]:
        REGISTRY[kind] = cls
        cls.kind = kind
        return cls
    return decorator


def get_adapter(kind: str) -> type[BaseAdapter]:
    if kind not in REGISTRY:
        raise ValueError(f"Unknown integration kind '{kind}'. Registered: {sorted(REGISTRY)}")
    return REGISTRY[kind]


@dataclass
class AdapterResult:
    ok: bool
    message: str = ""
    data: dict[str, Any] = field(default_factory=dict)


class BaseAdapter(ABC):
    kind: str = "base"
    display_name: str = "Base Adapter"
    supported_modes: tuple[str, ...] = ("mock", "live")
    capabilities: tuple[str, ...] = (
        "connect", "disconnect", "test_connection", "fetch_metadata", "validate_config", "health_check",
    )

    def __init__(self, config: dict[str, Any] | None = None, credentials: dict[str, Any] | None = None,
                 mode: str = "mock"):
        self.config = config or {}
        self.credentials = credentials or {}
        self.mode = mode
        self._connected = False

    @abstractmethod
    def connect(self) -> AdapterResult:
        """Establish a session (read-only by default)."""

    @abstractmethod
    def disconnect(self) -> AdapterResult:
        """Close any open session."""

    @abstractmethod
    def test_connection(self) -> AdapterResult:
        """Verify connectivity without mutating the remote system."""

    @abstractmethod
    def fetch_metadata(self) -> list[dict[str, Any]]:
        """Discover assets, endpoints, documents, or directory entries."""

    @abstractmethod
    def validate_config(self) -> AdapterResult:
        """Validate configuration before connecting."""

    @abstractmethod
    def health_check(self) -> AdapterResult:
        """Return health status and latency details."""

    def fetch_users(self) -> list[dict[str, Any]]:
        """Optional: discover users when the target system exposes identities."""
        return []

    def fetch_permissions(self) -> list[dict[str, Any]]:
        """Optional: discover permissions or ACLs."""
        return []

    def generate_scenarios(self) -> list[dict[str, Any]]:
        """Optional: derive security test scenarios from discovered metadata."""
        return []

    def describe(self) -> dict[str, Any]:
        return {
            "kind": self.kind, "display_name": self.display_name,
            "supported_modes": list(self.supported_modes),
            "capabilities": list(self.capabilities),
        }
