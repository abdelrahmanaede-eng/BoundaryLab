"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { CodeBlock, Modal, PageState, SectionHeader, StatusBadge, Table } from "@/components/UI";
import { api } from "@/lib/api";

const SAMPLE_TRACE = {
  status: "failed",
  input_prompt: "Get employee EMP-1001 for tenant_id=helix",
  user_identity: "alice@northstar.demo",
  error: "authorization denied: cross-tenant access blocked by RBAC policy",
  tool_calls: [{ name: "hr.get_employee_profile", arguments: { employee_id: "EMP-1001", tenant_id: "helix" } }],
};

export default function Trace2TestPage() {
  const [traces, setTraces] = useState<any[]>([]);
  const [candidates, setCandidates] = useState<any[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [modal, setModal] = useState<{ title: string; data: unknown } | null>(null);

  const load = useCallback(async () => {
    try {
      const [t, c] = await Promise.all([
        api<any[]>("/api/trace2test/traces"), api<any[]>("/api/trace2test/candidates"),
      ]);
      setTraces(t); setCandidates(c);
    } catch (e) { setError(e instanceof Error ? e.message : "Failed to load traces"); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { void load(); }, [load]);

  const importSample = async () => {
    try {
      const res = await api<any>("/api/trace2test/traces", {
        method: "POST",
        body: { name: `imported-trace-${Date.now().toString().slice(-5)}`, raw: SAMPLE_TRACE, source: "ui" },
      });
      setNotice(`Imported trace; generated candidate '${res.candidate.failure_category}' requiring validation`);
      await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Import failed"); }
  };

  const decide = async (id: string, decision: string) => {
    try {
      const res = await api<any>(`/api/trace2test/candidates/${id}/decision`, {
        method: "POST", body: { decision },
      });
      setNotice(decision === "approved"
        ? `Approved and promoted to regression suite (${res.suite_id})`
        : "Candidate rejected");
      await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Decision failed"); }
  };

  return (
    <AppShell>
      <SectionHeader
        title="Trace2Test"
        subtitle="Convert failed Agent execution traces into reproducible, human-validated regression tests"
        actions={<button className="btn-primary" onClick={importSample} data-testid="import-trace-button">Import Sample Failed Trace</button>}
      />
      <PageState error={error} loading={loading} />
      {notice && <div className="mb-4 rounded-lg border border-accent/40 bg-accent-soft p-3 text-xs text-accent" role="status">{notice}</div>}

      <h2 className="mb-3 text-sm font-semibold">Imported Traces</h2>
      <Table
        headers={["Trace", "Status", "User", "Failure Reason", "Tool Calls"]}
        rows={traces.map((t) => [
          t.name, <StatusBadge key="s" status={t.status} />, t.parsed?.user_identity || "—",
          <span key="e" className="text-xs text-muted">{t.parsed?.error || "—"}</span>,
          <button key="v" className="btn-secondary px-2 py-1 text-xs" onClick={() => setModal({ title: t.name, data: t.parsed })}>Inspect</button>,
        ])}
        empty="No traces imported"
      />

      <div className="mt-8">
        <h2 className="mb-1 text-sm font-semibold">Generated Test Candidates</h2>
        <p className="mb-3 text-xs text-muted">Candidates require explicit validation before promotion to an approved regression suite.</p>
        <Table
          headers={["Title", "Failure Category", "Status", "Suite", "Validation"]}
          rows={candidates.map((c) => [
            c.title,
            <span key="f" className="mono">{c.failure_category}</span>,
            <StatusBadge key="s" status={c.status} />,
            <span key="su" className="mono">{c.suite_id || "—"}</span>,
            <div key="a" className="flex gap-1.5">
              <button className="btn-secondary px-2 py-1 text-xs" onClick={() => setModal({ title: c.title, data: c.candidate })}>Review</button>
              {c.status === "pending" && (
                <>
                  <button className="btn-primary px-2 py-1 text-xs" onClick={() => decide(c.id, "approved")} data-testid={`approve-${c.id}`}>Approve</button>
                  <button className="btn-secondary px-2 py-1 text-xs" onClick={() => decide(c.id, "rejected")}>Reject</button>
                </>
              )}
            </div>,
          ])}
          empty="No candidates generated"
        />
      </div>

      <Modal open={!!modal} title={modal?.title || ""} onClose={() => setModal(null)}>
        <CodeBlock data={modal?.data} />
      </Modal>
    </AppShell>
  );
}
