"use client";

import React from "react";
import { AppShell } from "@/components/AppShell";
import { SectionHeader } from "@/components/UI";

const SECTIONS = [
  {
    title: "Quick Start",
    body: "Copy .env.example to .env, run docker compose up --build, open http://localhost:3000, and click Load Demo Environment. Automatic migrations and demo initialization are supported via DEMO_AUTO_LOAD=true.",
  },
  {
    title: "Demo Credentials",
    body: "platform_admin: admin@northstar.demo / DemoAdmin123! · engineer: alice@northstar.demo / DemoUser123! · security_lead: hr-manager@northstar.demo / DemoUser123! · viewer (tenant Helix): viewer@helix.demo / DemoUser123!",
  },
  {
    title: "Architecture",
    body: "Modular monolith: FastAPI + SQLAlchemy 2.0 + Alembic backend, Next.js + TypeScript + Tailwind frontend. Layers: API routes, business logic, deterministic security engine, evaluation engine, integration adapters, and database. SQLite is used for quick local start; PostgreSQL and Redis are configured in Docker Compose.",
  },
  {
    title: "Deterministic Security Engine",
    body: "All 12 security categories are evaluated with deterministic rules: unauthorized API access, cross-tenant access, privilege escalation, RBAC violations, IDOR, prompt injection (EN/AR), tool argument manipulation, sensitive data exposure, unauthorized tool execution, identity spoofing, excessive permissions, and insecure integration configuration. No LLM judgment is used for security decisions.",
  },
  {
    title: "Informatica Integration",
    body: "Live mode is spec-driven: supply your tenant's official IDMC/CDI OpenAPI specification and OAuth bearer token; BoundaryLab invokes only safe GET operations defined in that specification and never invents endpoints. Mock mode ships realistic sample assets and governance metadata for demos.",
  },
  {
    title: "LDAP / Active Directory",
    body: "Uses ldap3 with read-only search operations by default. Requires TLS when binding with a password. Supports user/group synchronization, role mapping, permission simulation, and a Docker-based demo LDAP server.",
  },
  {
    title: "MCP Integration",
    body: "Supports stdio and Streamable HTTP JSON-RPC 2.0 transports with tool discovery (tools/list), schema inspection, and isolated tool invocation (tools/call). Demo MCP server is included at demo/mcp_server/server.py.",
  },
  {
    title: "Custom Integration SDK",
    body: "Subclass BaseAdapter, implement connect/disconnect/test_connection/fetch_metadata/validate_config/health_check, decorate with @register_adapter('your_kind'), and import the module. See backend/app/integrations/example.py.",
  },
  {
    title: "Security Limitations",
    body: "Sandbox execution never performs destructive operations against real systems. Live integrations require explicit opt-in, TLS, encrypted credentials, and host allowlisting. This platform is a testing tool, not a runtime enforcement gateway; findings must be validated before remediation.",
  },
];

export default function DocsPage() {
  return (
    <AppShell>
      <SectionHeader
        title="Documentation"
        subtitle="Platform guide, integration references and security model"
        actions={<a className="btn-primary" href="/api/docs" target="_blank" rel="noreferrer">Open API Reference</a>}
      />
      <div className="grid gap-4 md:grid-cols-2">
        {SECTIONS.map((s) => (
          <div key={s.title} className="card">
            <h2 className="mb-2 text-sm font-semibold">{s.title}</h2>
            <p className="text-xs leading-relaxed text-muted">{s.body}</p>
          </div>
        ))}
      </div>
    </AppShell>
  );
}
