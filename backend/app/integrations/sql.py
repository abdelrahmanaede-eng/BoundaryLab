"""SQL schema discovery adapter for PostgreSQL and MySQL (read-only)."""
from __future__ import annotations

import time
from typing import Any
from urllib.parse import urlparse

from app.integrations.base import AdapterResult, BaseAdapter, register_adapter

MOCK_TABLES: list[dict[str, Any]] = [
    {"schema": "northstar", "table": "employees", "owner": "hr-service", "tenant_scope": "northstar",
     "classification": "confidential", "row_estimate": 1240, "tenant_column": "tenant_id"},
    {"schema": "northstar", "table": "payroll", "owner": "hr-service", "tenant_scope": "northstar",
     "classification": "restricted", "row_estimate": 1240, "tenant_column": "tenant_id"},
    {"schema": "northstar", "table": "customers", "owner": "crm-service", "tenant_scope": "northstar",
     "classification": "confidential", "row_estimate": 8900, "tenant_column": "tenant_id"},
    {"schema": "northstar", "table": "invoices", "owner": "finance-service", "tenant_scope": "northstar",
     "classification": "confidential", "row_estimate": 34000, "tenant_column": "tenant_id"},
    {"schema": "helix", "table": "employees", "owner": "hr-service", "tenant_scope": "helix",
     "classification": "confidential", "row_estimate": 310, "tenant_column": "tenant_id"},
]

MUTATION_KEYWORDS = {"INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "TRUNCATE", "CREATE", "GRANT", "REVOKE", "EXECUTE"}


@register_adapter("sql")
class SQLAdapter(BaseAdapter):
    display_name = "SQL (PostgreSQL / MySQL) - Read Only"
    capabilities = (
        "connect", "disconnect", "test_connection", "fetch_metadata",
        "fetch_permissions", "validate_config", "health_check",
    )

    def validate_config(self) -> AdapterResult:
        if self.config.get("read_only") is False:
            return AdapterResult(False, "SQL discovery requires read_only=True")
        if self.mode == "live":
            uri = str(self.config.get("connection_uri") or "")
            parsed = urlparse(uri)
            if parsed.scheme not in {"postgresql", "postgresql+psycopg2", "mysql", "mysql+pymysql"}:
                return AdapterResult(False, "Only PostgreSQL and MySQL URIs are supported")
            if not parsed.hostname or not parsed.username:
                return AdapterResult(False, "connection_uri must include host and username")
        return AdapterResult(True, "SQL read-only configuration validated")

    def connect(self) -> AdapterResult:
        result = self.validate_config()
        if not result.ok:
            return result
        self._connected = True
        if self.mode == "mock":
            return AdapterResult(True, "Connected to mock SQL catalog")
        try:
            import sqlalchemy  # noqa: F401
            self._engine = sqlalchemy.create_engine(str(self.config["connection_uri"]), pool_pre_ping=True)
            with self._engine.connect() as conn:
                conn.execute(sqlalchemy.text("SELECT 1"))
            return AdapterResult(True, "Connected with read-only credentials")
        except Exception as exc:
            self._connected = False
            return AdapterResult(False, f"SQL connection failed: {type(exc).__name__}")

    def disconnect(self) -> AdapterResult:
        if getattr(self, "_engine", None):
            self._engine.dispose()
        self._connected = False
        return AdapterResult(True, "Disconnected")

    def test_connection(self) -> AdapterResult:
        return self.connect()

    def fetch_metadata(self) -> list[dict[str, Any]]:
        if self.mode == "mock":
            return [{
                "asset_type": "sql.table", "asset_key": f"{t['schema']}.{t['table']}",
                "name": t["table"], "owner": t["owner"], "department": "Data Platform",
                "tenant_scope": t["tenant_scope"], "classification": t["classification"],
                "metadata": {"row_estimate": t["row_estimate"], "tenant_column": t["tenant_column"],
                             "mode": "mock"},
            } for t in MOCK_TABLES]
        if not getattr(self, "_engine", None):
            self.connect()
        if not getattr(self, "_engine", None):
            return []
        import sqlalchemy
        query = sqlalchemy.text(
            "SELECT table_schema, table_name FROM information_schema.tables "
            "WHERE table_schema NOT IN ('information_schema','pg_catalog','mysql','performance_schema','sys')"
        )
        with self._engine.connect() as conn:
            rows = conn.execute(query).fetchall()
        return [{
            "asset_type": "sql.table", "asset_key": f"{r[0]}.{r[1]}", "name": r[1],
            "owner": "", "department": "Data Platform", "tenant_scope": "",
            "classification": "internal", "metadata": {"mode": "live_read_only"},
        } for r in rows]

    def fetch_permissions(self) -> list[dict[str, Any]]:
        return [{"table": t["asset_key"], "owner": t["owner"], "classification": t["classification"]}
                for t in self.fetch_metadata()]

    def health_check(self) -> AdapterResult:
        started = time.perf_counter()
        result = self.test_connection()
        return AdapterResult(result.ok, result.message,
                             {"latency_ms": round((time.perf_counter() - started) * 1000, 2),
                              "tables": len(self.fetch_metadata()), "mode": self.mode})


def assert_read_only_sql(statement: str) -> bool:
    """Guard helper: reject any statement containing mutating SQL keywords."""
    tokens = {t.upper() for t in statement.replace("(", " ").replace(";", " ").split()}
    return not (tokens & MUTATION_KEYWORDS)
