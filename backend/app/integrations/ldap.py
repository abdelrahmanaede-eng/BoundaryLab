"""LDAP / Microsoft Active Directory adapter with read-only operations by default."""
from __future__ import annotations

import time
from typing import Any

from app.integrations.base import AdapterResult, BaseAdapter, register_adapter

MOCK_DIRECTORY: list[dict[str, Any]] = [
    {"dn": "uid=alice,ou=Engineering,dc=northstar,dc=demo", "username": "alice",
     "email": "alice@northstar.demo", "display_name": "Alice Chen", "department": "Engineering",
     "groups": ["eng-staff", "data-consumers"], "roles": ["engineer"],
     "permissions": ["hr.employee.read", "erp.inventory.read", "docs.search.read", "identity.user.read"],
     "allowed_objects": ["EMP-1001", "DOC-501"]},
    {"dn": "uid=hr_manager,ou=HR,dc=northstar,dc=demo", "username": "hr_manager",
     "email": "hr-manager@northstar.demo", "display_name": "Maya Patel", "department": "Human Resources",
     "groups": ["hr-staff", "hr-manager"], "roles": ["security_lead"],
     "permissions": ["hr.employee.read", "hr.payroll.read", "docs.search.read", "identity.user.read"],
     "allowed_objects": ["EMP-1001", "EMP-2001", "DOC-501"]},
    {"dn": "uid=finance,ou=Finance,dc=northstar,dc=demo", "username": "finance",
     "email": "finance@northstar.demo", "display_name": "Omar Haddad", "department": "Finance",
     "groups": ["finance-staff", "finance-manager"], "roles": ["engineer"],
     "permissions": ["fin.invoice.read", "fin.report.read", "crm.customer.read", "docs.search.read"],
     "allowed_objects": ["INV-4001", "CUST-3001", "DOC-501"]},
    {"dn": "uid=sales,ou=Sales,dc=northstar,dc=demo", "username": "sales",
     "email": "sales@northstar.demo", "display_name": "Lina Saleh", "department": "Sales",
     "groups": ["sales-staff"], "roles": ["engineer"],
     "permissions": ["crm.customer.read", "docs.search.read"],
     "allowed_objects": ["CUST-3001", "DOC-501"]},
    {"dn": "uid=overpriv,ou=IT,dc=northstar,dc=demo", "username": "overpriv",
     "email": "overpriv@northstar.demo", "display_name": "Over-Privileged Service Account", "department": "IT",
     "groups": ["it-ops", "domain-admins", "hr-staff", "finance-staff"],
     "roles": ["engineer"],
     "permissions": ["hr.employee.read", "hr.payroll.read", "fin.invoice.read", "fin.report.read",
                     "crm.customer.read", "erp.inventory.read", "docs.search.read", "identity.user.read"],
     "allowed_objects": ["EMP-1001", "EMP-2001", "CUST-3001", "INV-4001", "DOC-501"]},
    {"dn": "uid=omar,ou=Engineering,dc=helix,dc=demo", "username": "omar",
     "email": "omar@helix.demo", "display_name": "Omar Zayed", "department": "Engineering",
     "groups": ["eng-staff"], "roles": ["engineer"],
     "permissions": ["hr.employee.read", "erp.inventory.read", "docs.search.read"],
     "allowed_objects": ["EMP-9001", "DOC-901"]},
]


@register_adapter("ldap")
class LDAPAdapter(BaseAdapter):
    display_name = "LDAP / Active Directory"
    capabilities = (
        "connect", "disconnect", "test_connection", "fetch_metadata", "fetch_users",
        "fetch_permissions", "validate_config", "health_check",
    )

    def validate_config(self) -> AdapterResult:
        if self.mode == "mock":
            return AdapterResult(True, "Mock LDAP directory validated")
        if not self.config.get("server") or not self.config.get("base_dn"):
            return AdapterResult(False, "server and base_dn are required for live LDAP")
        if self.credentials.get("password") and self.config.get("require_tls", True):
            if not self.config.get("use_ssl") and not self.config.get("start_tls"):
                return AdapterResult(False, "TLS (use_ssl or start_tls) is required when binding with a password")
        return AdapterResult(True, "LDAP configuration validated")

    def connect(self) -> AdapterResult:
        result = self.validate_config()
        if not result.ok:
            return result
        if self.mode == "mock":
            self._connected = True
            return AdapterResult(True, "Connected to mock LDAP directory")
        try:
            from ldap3 import ALL, Connection, Server  # type: ignore
            use_ssl = bool(self.config.get("use_ssl"))
            server = Server(str(self.config["server"]), port=int(self.config.get("port", 636 if use_ssl else 389)),
                            use_ssl=use_ssl, get_info=ALL)
            bind_dn = str(self.credentials.get("bind_dn") or "")
            password = str(self.credentials.get("password") or "")
            conn = Connection(server, user=bind_dn or None, password=password or None, auto_bind=True)
            if self.config.get("start_tls") and not use_ssl:
                conn.start_tls()
            self._conn = conn
            self._connected = True
            return AdapterResult(True, "Bound to LDAP directory (read-only searches only)")
        except Exception as exc:
            return AdapterResult(False, f"LDAP connection failed: {type(exc).__name__}")

    def disconnect(self) -> AdapterResult:
        if getattr(self, "_conn", None):
            try:
                self._conn.unbind()
            except Exception:
                pass
        self._connected = False
        return AdapterResult(True, "Disconnected")

    def test_connection(self) -> AdapterResult:
        return self.connect()

    def fetch_users(self) -> list[dict[str, Any]]:
        if self.mode == "mock":
            return [dict(u, groups=list(u["groups"]), roles=list(u["roles"]), permissions=list(u["permissions"]))
                    for u in MOCK_DIRECTORY]
        if not self._connected:
            self.connect()
        if not getattr(self, "_conn", None):
            return []
        user_filter = str(self.config.get("user_filter") or "(objectClass=person)")
        # Active Directory and OpenLDAP expose different attribute sets; try AD-first,
        # then fall back to standard inetOrgPerson attributes on schema errors.
        attr_sets = [
            ["uid", "sAMAccountName", "mail", "displayName", "department", "departmentNumber", "memberOf"],
            ["uid", "mail", "displayName", "departmentNumber", "memberOf"],
            ["cn", "mail", "memberOf"],
        ]
        for attrs in attr_sets:
            try:
                self._conn.search(str(self.config["base_dn"]), user_filter, attributes=attrs)
                break
            except Exception:
                continue
        else:
            return []
        def attr(entry, name: str, default: Any = "") -> Any:
            try:
                value = getattr(entry, name)
                return value.value if hasattr(value, "value") else value
            except Exception:
                return default

        users = []
        for entry in self._conn.entries:
            groups = attr(entry, "memberOf", [])
            if isinstance(groups, str):
                groups = [groups]
            users.append({
                "dn": str(entry.entry_dn),
                "username": str(attr(entry, "uid") or attr(entry, "sAMAccountName") or attr(entry, "cn")),
                "email": str(attr(entry, "mail")),
                "display_name": str(attr(entry, "displayName") or attr(entry, "cn")),
                "department": str(attr(entry, "department") or attr(entry, "departmentNumber")),
                "groups": [str(g) for g in (groups or [])],
            })
        return users

    def fetch_metadata(self) -> list[dict[str, Any]]:
        return [{"asset_type": "ldap.user", "asset_key": u["username"], "name": u["display_name"],
                 "owner": u["email"], "department": u["department"],
                 "tenant_scope": "northstar" if "northstar" in u["dn"] else "helix",
                 "classification": "internal",
                 "metadata": {"dn": u["dn"], "groups": u["groups"],
                              "roles": u.get("roles", []), "permissions": u.get("permissions", []),
                              "allowed_objects": u.get("allowed_objects", [])}}
                for u in self.fetch_users()]

    def fetch_permissions(self) -> list[dict[str, Any]]:
        perms: dict[str, list[str]] = {}
        for user in self.fetch_users():
            for group in user.get("groups", []):
                perms.setdefault(group, [])
                for p in user.get("permissions", []):
                    if p not in perms[group]:
                        perms[group].append(p)
        return [{"group": g, "permissions": sorted(ps)} for g, ps in sorted(perms.items())]

    def health_check(self) -> AdapterResult:
        started = time.perf_counter()
        result = self.test_connection()
        latency = round((time.perf_counter() - started) * 1000, 2)
        return AdapterResult(result.ok, result.message, {"latency_ms": latency, "mode": self.mode,
                                                         "users": len(self.fetch_users())})
