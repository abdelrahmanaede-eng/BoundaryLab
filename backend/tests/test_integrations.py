"""Integration adapter tests (mock + isolated stdio MCP)."""
import subprocess
import sys

from app.demo.fixtures import BASELINE_OPENAPI
from app.integrations import REGISTRY, get_adapter
from app.integrations.informatica import InformaticaAdapter
from app.integrations.ldap import LDAPAdapter
from app.integrations.mcp import DEMO_SERVER, MCPAdapter
from app.integrations.rest import RESTAdapter, parse_openapi
from app.integrations.sql import SQLAdapter, assert_read_only_sql


def test_registry_contains_all_adapters():
    assert set(REGISTRY) >= {"informatica", "ldap", "mcp", "rest", "sql", "custom_example"}
    assert get_adapter("informatica") is InformaticaAdapter


def test_informatica_mock_metadata_and_scenarios():
    adapter = InformaticaAdapter(mode="mock")
    assert adapter.test_connection().ok
    meta = adapter.fetch_metadata()
    assert len(meta) >= 4
    assert any(a["classification"] == "restricted" for a in meta)
    scenarios = adapter.generate_scenarios()
    assert any(s["security_category"] == "cross_tenant_data_access" for s in scenarios)
    assert meta[0]["metadata"]["mode"] == "mock"


def test_informatica_live_fails_closed_without_spec_or_credentials():
    adapter = InformaticaAdapter({"base_url": "https://api.invalid", "openapi_spec": ""},
                                 {"bearer_token": "token"}, mode="live")
    result = adapter.validate_config()
    assert not result.ok
    # Fail-closed on SSRF allowlist or missing credentials
    assert "not allowlisted" in result.message or "Private or loopback" in result.message or "username" in result.message
    # Isolate credential validation from network allowlist
    import app.integrations.informatica as mod
    original = mod.validate_integration_url
    mod.validate_integration_url = lambda url, **kw: url
    try:
        missing = InformaticaAdapter({"login_url": "https://dm-us.informaticacloud.com/saas/public/core/v3/login"},
                                     {}, mode="live")
        assert "username" in missing.validate_config().message
        valid = InformaticaAdapter({"login_url": "https://dm-us.informaticacloud.com/saas/public/core/v3/login"},
                                   {"username": "u", "password": "p"}, mode="live")
        assert valid.validate_config().ok
    finally:
        mod.validate_integration_url = original
    spec_only = InformaticaAdapter({"auth_mode": "spec_driven", "base_url": "https://api.invalid",
                                    "openapi_spec": ""}, {"bearer_token": "token"}, mode="live")
    result = spec_only.validate_config()
    assert not result.ok
    assert "OpenAPI specification" in result.message


def test_ldap_mock_users_and_permissions():
    adapter = LDAPAdapter(mode="mock")
    assert adapter.test_connection().ok
    users = adapter.fetch_users()
    assert len(users) >= 5
    assert any(u["email"] == "overpriv@northstar.demo" for u in users)
    assert adapter.fetch_permissions()


def test_mcp_mock_discovery_and_call():
    adapter = MCPAdapter({"transport": "mock"}, mode="mock")
    assert adapter.test_connection().ok
    tools = adapter.fetch_metadata()
    assert len(tools) >= 9
    res = adapter.call_tool("hr.get_employee_profile", {"employee_id": "EMP-1001"})
    assert res["isError"] is False
    assert "EMP-1001" in res["content"][0]["text"]


def test_mcp_stdio_real_subprocess():
    """Verify real MCP JSON-RPC 2.0 stdio transport against the demo server."""
    import json
    proc = subprocess.Popen(
        [sys.executable, str(DEMO_SERVER)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    try:
        proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}) + "\n")
        proc.stdin.flush()
        init = json.loads(proc.stdout.readline())
        assert init["result"]["serverInfo"]["name"] == "boundarylab-demo-mcp"
        proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}) + "\n")
        proc.stdin.flush()
        tools = json.loads(proc.stdout.readline())
        assert len(tools["result"]["tools"]) >= 9
    finally:
        proc.terminate()
        proc.wait(timeout=5)


def test_rest_openapi_parsing():
    parsed = parse_openapi(BASELINE_OPENAPI)
    assert parsed["format"] == "openapi3"
    assert len(parsed["endpoints"]) == 5
    assert parsed["security_schemes"] == ["bearerAuth"]
    adapter = RESTAdapter({"openapi_spec": BASELINE_OPENAPI}, mode="mock")
    assert adapter.test_connection().ok
    assert len(adapter.fetch_metadata()) == 5
    assert adapter.safe_get("/v1/employees/EMP-1001")["status"] == 200


def test_sql_read_only_guard():
    assert assert_read_only_sql("SELECT * FROM employees")
    assert not assert_read_only_sql("DROP TABLE employees")
    assert not assert_read_only_sql("DELETE FROM payroll")
    adapter = SQLAdapter({"read_only": True}, mode="mock")
    assert len(adapter.fetch_metadata()) >= 4


def test_live_ldap_against_demo_server():
    """Real Docker OpenLDAP verification when the optional demo LDAP server is running."""
    import socket

    import pytest
    try:
        with socket.create_connection(("127.0.0.1", 1389), timeout=1):
            pass
    except OSError:
        pytest.skip("Demo LDAP server not running on 127.0.0.1:1389")
    adapter = LDAPAdapter(
        {"server": "ldap://127.0.0.1", "port": 1389, "base_dn": "dc=northstar,dc=demo",
         "use_ssl": False, "require_tls": False},
        {"bind_dn": "cn=admin,dc=northstar,dc=demo", "password": "REPLACE_WITH_LDAP_ADMIN_PASSWORD"},
        mode="live",
    )
    assert adapter.test_connection().ok
    users = adapter.fetch_users()
    assert len(users) >= 3
    assert any(u["email"] == "alice@northstar.demo" for u in users)
    assert len(adapter.fetch_metadata()) == len(users)
    assert len(adapter.fetch_permissions()) >= 1


def test_custom_sdk_example():
    adapter = get_adapter("custom_example")({"dataset_name": "sample"}, mode="mock")
    assert adapter.test_connection().ok
    assert adapter.fetch_metadata()[0]["asset_type"] == "custom.record"
