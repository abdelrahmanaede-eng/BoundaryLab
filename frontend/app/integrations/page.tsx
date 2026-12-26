"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { CodeBlock, Modal, PageState, SectionHeader, StatusBadge, Table } from "@/components/UI";
import { api } from "@/lib/api";

export default function IntegrationsPage() {
  const [integrations, setIntegrations] = useState<any[]>([]);
  const [catalog, setCatalog] = useState<any[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState("");
  const [modal, setModal] = useState<{ title: string; data: unknown } | null>(null);

  const load = useCallback(async () => {
    try {
      const [i, c] = await Promise.all([api<any[]>("/api/integrations"), api<any[]>("/api/integrations/catalog")]);
      setIntegrations(i); setCatalog(c);
    } catch (e) { setError(e instanceof Error ? e.message : "Failed to load integrations"); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { void load(); }, [load]);

  const action = async (id: string, endpoint: string, label: string) => {
    setBusyId(id); setError("");
    try {
      const res = await api<any>(`/api/integrations/${id}/${endpoint}`, { method: "POST", body: {} });
      if (Array.isArray(res)) {
        setModal({ title: `${label} — ${res.length} records`, data: res.slice(0, 12) });
      } else {
        setModal({ title: `${label} result`, data: res });
      }
      setNotice(`${label} completed`);
      await load();
    } catch (e) { setError(e instanceof Error ? e.message : `${label} failed`); }
    finally { setBusyId(""); }
  };

  const checkAll = async () => {
    setBusyId("all"); setError("");
    try {
      const res = await api<any>("/api/integrations/health/all", { method: "POST", body: {} });
      setNotice(`Health checked ${res.results.length} integrations`);
      await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Health check failed"); }
    finally { setBusyId(""); }
  };

  return (
    <AppShell>
      <SectionHeader
        title="Enterprise Integration Hub"
        subtitle="Modular adapters for Informatica, LDAP/AD, MCP, REST APIs, SQL and custom SDK integrations"
        actions={<button className="btn-primary" onClick={checkAll} disabled={busyId === "all"} data-testid="health-all-button">
          {busyId === "all" ? "Checking..." : "Check All Health"}
        </button>}
      />
      <PageState error={error} loading={loading} />
      {notice && <div className="mb-4 rounded-lg border border-accent/40 bg-accent-soft p-3 text-xs text-accent" role="status">{notice}</div>}

      <Table
        headers={["Integration", "Kind", "Mode", "Status", "Latency", "Actions"]}
        rows={integrations.map((i) => [
          <span key="n" className="font-medium">{i.name}</span>,
          <span key="k" className="mono">{i.kind}</span>,
          <StatusBadge key="m" status={i.mode} />,
          <StatusBadge key="s" status={i.status} />,
          <span key="l" className="mono">{i.health?.latency_ms ?? "—"} ms</span>,
          <div key="a" className="flex flex-wrap gap-1.5">
            <button className="btn-secondary px-2 py-1 text-xs" disabled={busyId === i.id}
                    onClick={() => action(i.id, "health", "Health Check")} data-testid={`health-${i.id}`}>Health</button>
            <button className="btn-secondary px-2 py-1 text-xs" disabled={busyId === i.id}
                    onClick={() => action(i.id, "metadata", "Metadata")}>Metadata</button>
            <button className="btn-secondary px-2 py-1 text-xs" disabled={busyId === i.id}
                    onClick={() => action(i.id, "permissions", "Permissions")}>Permissions</button>
            {i.kind === "informatica" && (
              <button className="btn-secondary px-2 py-1 text-xs" disabled={busyId === i.id}
                      onClick={() => action(i.id, "scenarios", "Generated Scenarios")}>Scenarios</button>
            )}
            {i.kind === "mcp" && (
              <button className="btn-secondary px-2 py-1 text-xs" disabled={busyId === i.id}
                      onClick={async () => {
                        setBusyId(i.id);
                        try {
                          const res = await api<any>(`/api/integrations/${i.id}/mcp/call?name=hr.get_employee_profile`, {
                            method: "POST", body: { employee_id: "EMP-1001" },
                          });
                          setModal({ title: "MCP tools/call (sandbox)", data: res });
                        } catch (e) { setError(e instanceof Error ? e.message : "MCP call failed"); }
                        finally { setBusyId(""); }
                      }}>Test MCP Call</button>
            )}
          </div>,
        ])}
        empty="No integrations configured — load the demo environment"
      />

      <div className="mt-8">
        <h2 className="mb-3 text-sm font-semibold">Registered Adapter SDK</h2>
        <Table
          headers={["Adapter", "Kind", "Modes", "Capabilities"]}
          rows={catalog.map((c) => [
            c.display_name, <span key="k" className="mono">{c.kind}</span>,
            c.supported_modes.join(", "),
            <span key="c" className="text-xs text-muted">{c.capabilities.join(" · ")}</span>,
          ])}
        />
      </div>

      <Modal open={!!modal} title={modal?.title || ""} onClose={() => setModal(null)}>
        <CodeBlock data={modal?.data} />
      </Modal>
    </AppShell>
  );
}
