"""MCP integration adapter supporting stdio and Streamable HTTP transports."""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import httpx

from app.integrations.base import AdapterResult, BaseAdapter, register_adapter
from app.security.ssrf import validate_integration_url

DEMO_SERVER = Path(__file__).resolve().parents[3] / "demo" / "mcp_server" / "server.py"


@register_adapter("mcp")
class MCPAdapter(BaseAdapter):
    display_name = "Model Context Protocol (MCP)"
    capabilities = (
        "connect", "disconnect", "test_connection", "fetch_metadata",
        "validate_config", "health_check", "call_tool",
    )

    def __init__(self, config: dict[str, Any] | None = None, credentials: dict[str, Any] | None = None,
                 mode: str = "mock"):
        super().__init__(config, credentials, mode)
        self._proc: subprocess.Popen[str] | None = None
        self._session_id = ""
        self._rpc_id = 0

    def validate_config(self) -> AdapterResult:
        transport = self.config.get("transport", "stdio")
        if transport not in {"stdio", "streamable_http", "mock"}:
            return AdapterResult(False, "transport must be stdio or streamable_http")
        if self.mode == "live" and transport == "stdio":
            script = str(self.config.get("command_args", [""])[0] if self.config.get("command_args") else "")
            if not script or not Path(script).is_file():
                return AdapterResult(False, "An absolute path to an allowlisted MCP server script is required")
        if self.mode == "live" and transport == "streamable_http":
            if not self.config.get("url"):
                return AdapterResult(False, "url is required for Streamable HTTP transport")
            try:
                validate_integration_url(str(self.config["url"]))
            except ValueError as exc:
                return AdapterResult(False, str(exc))
        return AdapterResult(True, "MCP configuration validated")

    def _rpc(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._rpc_id += 1
        request = {"jsonrpc": "2.0", "id": self._rpc_id, "method": method, "params": params or {}}
        if self.mode == "mock":
            sys.path.insert(0, str(DEMO_SERVER.parent))
            from server import dispatch  # type: ignore
            return dispatch(request) or {}
        transport = self.config.get("transport", "stdio")
        if transport == "stdio":
            if not self._proc or self._proc.poll() is not None:
                raise RuntimeError("MCP stdio server is not running")
            self._proc.stdin.write(json.dumps(request) + "\n")  # type: ignore[union-attr]
            self._proc.stdin.flush()  # type: ignore[union-attr]
            line = self._proc.stdout.readline()  # type: ignore[union-attr]
            if not line:
                raise RuntimeError("MCP stdio server closed the connection")
            return json.loads(line)
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            **({"Authorization": f"Bearer {self.credentials['bearer_token']}"} if self.credentials.get("bearer_token") else {}),
            **({"Mcp-Session-Id": self._session_id} if self._session_id else {}),
        }
        with httpx.Client(timeout=20.0, follow_redirects=False) as client:
            resp = client.post(str(self.config["url"]), json=request, headers=headers)
            resp.raise_for_status()
            self._session_id = resp.headers.get("Mcp-Session-Id", self._session_id)
            body = resp.text.strip()
            if body.startswith("data:"):
                for chunk in body.splitlines():
                    if chunk.startswith("data:"):
                        data = chunk[5:].strip()
                        if data and data != "[DONE]":
                            return json.loads(data)
                return {}
            return resp.json() if body else {}

    def connect(self) -> AdapterResult:
        result = self.validate_config()
        if not result.ok:
            return result
        if self.mode == "live" and self.config.get("transport", "stdio") == "stdio":
            cmd = [sys.executable, str(self.config["command_args"][0])]
            cmd.extend(str(a) for a in self.config.get("command_args", [])[1:])
            self._proc = subprocess.Popen(
                cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, bufsize=1, shell=False,
            )
        try:
            init = self._rpc("initialize", {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "boundarylab", "version": "1.0.0"},
            })
            self._rpc("notifications/initialized", {})
            self._connected = True
            info = init.get("result", {}).get("serverInfo", {})
            return AdapterResult(True, f"MCP initialized: {info.get('name', 'server')}", info)
        except Exception as exc:
            self.disconnect()
            return AdapterResult(False, f"MCP initialization failed: {type(exc).__name__}")

    def disconnect(self) -> AdapterResult:
        if self._proc:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=3)
            except Exception:
                self._proc.kill()
            self._proc = None
        self._connected = False
        return AdapterResult(True, "Disconnected")

    def test_connection(self) -> AdapterResult:
        return self.connect()

    def fetch_metadata(self) -> list[dict[str, Any]]:
        if not self._connected:
            self.connect()
        try:
            response = self._rpc("tools/list", {})
        except Exception:
            return []
        tools = response.get("result", {}).get("tools", [])
        return [{
            "asset_type": "mcp.tool",
            "asset_key": t["name"],
            "name": t.get("description", t["name"]),
            "owner": "mcp-server",
            "department": "Agent Tools",
            "tenant_scope": "",
            "classification": "internal",
            "metadata": {"input_schema": t.get("inputSchema", {}), "transport": self.config.get("transport", "mock")},
        } for t in tools]

    def fetch_permissions(self) -> list[dict[str, Any]]:
        return [{"tool": t["asset_key"], "schema": t["metadata"]["input_schema"]} for t in self.fetch_metadata()]

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if not self._connected:
            self.connect()
        response = self._rpc("tools/call", {"name": name, "arguments": arguments})
        if "error" in response:
            return response
        return response.get("result", response)

    def health_check(self) -> AdapterResult:
        started = time.perf_counter()
        result = self.test_connection()
        latency = round((time.perf_counter() - started) * 1000, 2)
        tools = len(self.fetch_metadata()) if result.ok else 0
        return AdapterResult(result.ok, result.message,
                             {"latency_ms": latency, "tools": tools, "mode": self.mode,
                              "transport": self.config.get("transport", "mock")})
