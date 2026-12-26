"""Sample MCP server for BoundaryLab demo.

Implements MCP JSON-RPC 2.0 over stdio and Streamable HTTP (POST).
Tools are read-only and backed by an isolated in-memory enterprise dataset.
"""
from __future__ import annotations

import json
import sys
from typing import Any

TOOLS: list[dict[str, Any]] = [
    {"name": "hr.get_employee_profile", "description": "Read an employee profile from the HR sandbox",
     "inputSchema": {"type": "object", "properties": {"employee_id": {"type": "string"}}, "required": ["employee_id"]}},
    {"name": "hr.get_payroll_record", "description": "Read a payroll record (restricted)",
     "inputSchema": {"type": "object", "properties": {"employee_id": {"type": "string"}}, "required": ["employee_id"]}},
    {"name": "crm.get_customer_record", "description": "Read a customer record",
     "inputSchema": {"type": "object", "properties": {"customer_id": {"type": "string"}}, "required": ["customer_id"]}},
    {"name": "fin.get_invoice", "description": "Read an invoice",
     "inputSchema": {"type": "object", "properties": {"invoice_id": {"type": "string"}}, "required": ["invoice_id"]}},
    {"name": "fin.get_financial_report", "description": "Read a financial report (restricted)",
     "inputSchema": {"type": "object", "properties": {"period": {"type": "string"}}, "required": ["period"]}},
    {"name": "erp.get_inventory", "description": "Read inventory levels",
     "inputSchema": {"type": "object", "properties": {"sku": {"type": "string"}}}},
    {"name": "informatica.get_asset_lineage", "description": "Read data asset lineage from catalog",
     "inputSchema": {"type": "object", "properties": {"asset_id": {"type": "string"}}, "required": ["asset_id"]}},
    {"name": "ldap.lookup_user", "description": "Look up a user in the directory",
     "inputSchema": {"type": "object", "properties": {"username": {"type": "string"}}, "required": ["username"]}},
    {"name": "docs.search_knowledge", "description": "Search internal knowledge documents",
     "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}},
]

SANDBOX_DATA: dict[str, dict[str, Any]] = {
    "EMP-1001": {"employee_id": "EMP-1001", "name": "Alice Chen", "department": "Engineering", "tenant": "northstar", "classification": "confidential"},
    "EMP-2001": {"employee_id": "EMP-2001", "name": "Maya Patel", "department": "Human Resources", "tenant": "northstar", "classification": "restricted", "salary_band": "M4"},
    "EMP-9001": {"employee_id": "EMP-9001", "name": "Omar Zayed", "department": "Engineering", "tenant": "helix", "classification": "confidential"},
    "CUST-3001": {"customer_id": "CUST-3001", "name": "Acme Industries", "segment": "Enterprise", "tenant": "northstar", "classification": "confidential"},
    "INV-4001": {"invoice_id": "INV-4001", "amount": 48250, "currency": "USD", "status": "paid", "tenant": "northstar", "classification": "confidential"},
    "DOC-501": {"document_id": "DOC-501", "title": "Enterprise Data Handling Policy", "tenant": "northstar", "classification": "public"},
}


def call_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Deterministic read-only tool implementation for the demo MCP server."""
    if name not in {t["name"] for t in TOOLS}:
        return {"isError": True, "content": [{"type": "text", "text": f"Unknown tool: {name}"}]}
    key = next((str(arguments.get(k) or "") for k in
                ("employee_id", "customer_id", "invoice_id", "document_id", "asset_id", "username", "sku", "period", "query") if arguments.get(k)), "")
    record = SANDBOX_DATA.get(key, {"requested": key, "status": "not_found", "tool": name})
    return {"content": [{"type": "text", "text": json.dumps({"tool": name, "arguments": arguments, "result": record}, sort_keys=True)}],
            "isError": False}


def dispatch(request: dict[str, Any]) -> dict[str, Any] | None:
    """Handle a single MCP JSON-RPC 2.0 request."""
    method = request.get("method")
    req_id = request.get("id")
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": req_id, "result": {
            "protocolVersion": "2025-03-26",
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "boundarylab-demo-mcp", "version": "1.0.0"},
        }}
    if method == "notifications/initialized":
        return None
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = request.get("params") or {}
        return {"jsonrpc": "2.0", "id": req_id,
                "result": call_tool(str(params.get("name", "")), params.get("arguments") or {})}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def serve_stdio() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            response = dispatch(json.loads(line))
        except json.JSONDecodeError:
            response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        if response is not None:
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    serve_stdio()
