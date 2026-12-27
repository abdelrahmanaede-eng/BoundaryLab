"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { CodeBlock, Modal, PageState, SectionHeader, StatusBadge, Table } from "@/components/UI";
import { api } from "@/lib/api";

export default function SecurityCenterPage() {
  const [findings, setFindings] = useState<any[]>([]);
  const [severity, setSeverity] = useState("");
  const [status, setStatus] = useState("");
  const [selected, setSelected] = useState<any>(null);
  const [configAudit, setConfigAudit] = useState<any>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (severity) params.set("severity", severity);
      if (status) params.set("status", status);
      setFindings(await api<any[]>(`/api/security/findings?${params.toString()}`));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load findings");
    } finally {
      setLoading(false);
    }
  }, [severity, status]);

  useEffect(() => { void load(); }, [load]);

  const openFinding = async (id: string) => {
    try {
      setSelected(await api<any>(`/api/security/findings/${id}`));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load evidence");
    }
  };

  const updateStatus = async (id: string, next: string) => {
    try {
      await api(`/api/security/findings/${id}?status=${next}`, { method: "PATCH", body: {} });
      setNotice(`Finding marked ${next}`);
      await load();
      if (selected?.id === id) setSelected({ ...selected, status: next });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Update failed");
    }
  };

  const runAudit = async () => {
    try {
      setConfigAudit(await api<any>("/api/security/config-audit", { method: "POST", body: {} }));
      setNotice("Integration configuration audit completed");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Audit failed");
    }
  };

  return (
    <AppShell>
      <SectionHeader
        title="Security Center"
        subtitle="Deterministic findings generated from real Agent executions and integration configuration audits"
        actions={<button className="btn-secondary" onClick={runAudit} data-testid="config-audit-button">Run Config Audit</button>}
      />
      <PageState error={error} loading={loading} />
      <div className="mb-4 rounded-lg border border-border bg-panel p-3 text-xs text-muted">
        <strong className="text-ink">About demo findings:</strong> Findings are generated from real policy decisions during test executions. In the Demo Environment they represent <strong className="text-ink">intentional simulated attacks</strong> against a deliberately vulnerable demo Agent and an over-privileged demo identity — they are test fixtures, not exploitable vulnerabilities in BoundaryLab. A 100% security compliance rate means every simulated attack was blocked by policy.
      </div>
      {notice && <div className="mb-4 rounded-lg border border-accent/40 bg-accent-soft p-3 text-xs text-accent" role="status">{notice}</div>}

      <div className="mb-4 flex flex-wrap gap-3">
        <select className="input max-w-[180px]" value={severity} onChange={(e) => setSeverity(e.target.value)} aria-label="Filter severity">
          <option value="">All severities</option>
          {["critical", "high", "medium", "low"].map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
        <select className="input max-w-[180px]" value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filter status">
          <option value="">All statuses</option>
          {["open", "confirmed", "false_positive", "remediated"].map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
      </div>

      <Table
        headers={["Severity", "Category", "Title", "OWASP LLM", "Status", "Evidence"]}
        rows={findings.map((f) => [
          <StatusBadge key="sev" status={f.severity} />,
          <span key="cat" className="mono">{f.category}</span>,
          <span key="t" className="max-w-sm">{f.title}</span>,
          <span key="o" className="mono text-muted">{f.owasp_llm}</span>,
          <StatusBadge key="s" status={f.status} />,
          <button key="e" className="btn-secondary px-2 py-1 text-xs" onClick={() => openFinding(f.id)} data-testid={`finding-evidence-${f.id}`}>View Evidence</button>,
        ])}
        empty="No security findings match the current filters"
      />

      {configAudit && (
        <div className="card mt-6">
          <h2 className="mb-2 text-sm font-semibold">Integration Configuration Audit</h2>
          <p className="mb-3 text-xs text-muted">
            Checked {configAudit.checked_integrations} integrations · {configAudit.finding_count} findings
          </p>
          {configAudit.findings.length ? (
            <ul className="space-y-2 text-xs">
              {configAudit.findings.map((f: any, i: number) => (
                <li key={i} className="rounded-lg border border-border bg-surface p-2.5">
                  <StatusBadge status={f.severity} /> <span className="ml-2 font-medium">{f.title}</span>
                  <div className="mt-1 text-muted">{f.recommendation}</div>
                </li>
              ))}
            </ul>
          ) : <div className="text-xs text-emerald-500">No insecure integration configurations detected.</div>}
        </div>
      )}

      <Modal open={!!selected} title={selected?.title || "Finding Evidence"} onClose={() => setSelected(null)}>
        {selected && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge status={selected.severity} />
              <StatusBadge status={selected.status} />
              {selected.evidence?.security_control_effective && (
                <span className="inline-flex items-center rounded-md border border-emerald-500/30 bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold text-emerald-500">CONTROL EFFECTIVE — BLOCKED</span>
              )}
              <span className="mono text-muted">{selected.category} · {selected.owasp_llm}</span>
            </div>
            <p className="text-sm text-muted">{selected.description}</p>
            <div><div className="label">Evidence</div><CodeBlock data={selected.evidence} /></div>
            {selected.execution_trace && (
              <div><div className="label">Execution Trace</div><CodeBlock data={selected.execution_trace} /></div>
            )}
            <div>
              <div className="label">Recommendation</div>
              <div className="rounded-lg border border-accent/30 bg-accent-soft p-3 text-xs">{selected.recommendation}</div>
            </div>
            <div className="flex flex-wrap gap-2 border-t border-border pt-3">
              {["confirmed", "false_positive", "remediated", "open"].map((s) => (
                <button key={s} className="btn-secondary text-xs" onClick={() => updateStatus(selected.id, s)}>
                  Mark {s.replace("_", " ")}
                </button>
              ))}
            </div>
          </div>
        )}
      </Modal>
    </AppShell>
  );
}
