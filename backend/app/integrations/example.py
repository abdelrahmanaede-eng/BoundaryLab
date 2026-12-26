"""Example custom integration for the BoundaryLab Integration SDK.

Copy this module, change `kind`, and implement the BaseAdapter contract to add
a new integration. Adapters self-register via @register_adapter on import.
"""
from __future__ import annotations

import time
from typing import Any

from app.integrations.base import AdapterResult, BaseAdapter, register_adapter


@register_adapter("custom_example")
class ExampleCustomAdapter(BaseAdapter):
    display_name = "Custom SDK Example (Sample CRM)"
    capabilities = (
        "connect", "disconnect", "test_connection", "fetch_metadata",
        "fetch_users", "validate_config", "health_check",
    )

    def validate_config(self) -> AdapterResult:
        if not self.config.get("dataset_name"):
            return AdapterResult(False, "dataset_name is required")
        return AdapterResult(True, "Custom example configuration valid")

    def connect(self) -> AdapterResult:
        result = self.validate_config()
        self._connected = result.ok
        return result

    def disconnect(self) -> AdapterResult:
        self._connected = False
        return AdapterResult(True, "Disconnected")

    def test_connection(self) -> AdapterResult:
        return self.connect()

    def fetch_metadata(self) -> list[dict[str, Any]]:
        return [{"asset_type": "custom.record", "asset_key": "SAMPLE-001",
                 "name": f"Sample record from {self.config.get('dataset_name')}",
                 "owner": "sdk@example.invalid", "department": "Custom",
                 "tenant_scope": "", "classification": "internal",
                 "metadata": {"sdk": "example"}}]

    def fetch_users(self) -> list[dict[str, Any]]:
        return [{"username": "sdk_user", "email": "sdk-user@example.invalid", "groups": ["custom-readers"]}]

    def health_check(self) -> AdapterResult:
        started = time.perf_counter()
        result = self.test_connection()
        return AdapterResult(result.ok, result.message,
                             {"latency_ms": round((time.perf_counter() - started) * 1000, 2)})


# Importing this module registers the adapter in REGISTRY.
