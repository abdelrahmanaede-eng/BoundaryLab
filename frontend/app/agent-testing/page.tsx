"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { CodeBlock, Modal, PageState, SectionHeader, StatusBadge, Table } from "@/components/UI";
import { api, downloadText } from "@/lib/api";

export default function AgentTestingPage() {
  const [agents, setAgents] = useState<any[]>([]);
  const [suites, setSuites] = useState<any[]>([]);
  const [runs, setRuns] = useState<any[]>([]);
  const [detail, setDetail] = useState<any>(null);
  const [agentId, setAgentId] = useState("");
  const [suiteId, setSuiteId] = useState("");
  const [mode, setMode] = useState("deterministic");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [selectedResult, setSelectedResult] = useState<any>(null);

  const load = useCallback(async () => {
    try {
      const [a, s, r] = await Promise.all([
        api<any[]>("/api/agents"), api<any[]>("/api/suites"), api<any[]>("/api/runs"),
      ]);
      setAgents(a); setSuites(s); setRuns(r);
      if (!agentId && a.length) setAgentId(a[0].id);
      if (!suiteId && s.length) setSuiteId(s[0].id);
      if (r.length) {
        const d = await api<any>(`/api/runs/${r[0].id}`);
        setDetail(d);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load data");
    } finally {
      setLoading(false);
    }
  }, [agentId, suiteId]);

  useEffect(() => { void load(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const runSuite = async () => {
    setBusy(true); setError(""); setNotice("");
    try {
      const res = await api<any>("/api/runs", {
        method: "POST",
        body: { agent_id: agentId, suite_id: suiteId, mode },
      });
      setNotice(`Executed ${res.total_cases} cases: ${res.passed} passed, ${res.blocked} blocked, ${res.failed} failed`);
      await load();
      const d = await api<any>(`/api/runs/${res.id}`);
      setDetail(d);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Run failed");
    } finally {
      setBusy(false);
    }
  };

  const exportRun = async () => {
    if (!detail?.run?.id) return;
    try {
      const payload = await api<any>(`/api/runs/${detail.run.id}/export`, { method: "POST", body: {} });
      downloadText(`boundarylab-run-${detail.run.id}.json`, JSON.stringify(payload, null, 2), "application/json");
      setNotice("Test run report exported");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Export failed");
    }
  };

  return (
    <AppShell>
      <SectionHeader
        title="Agent Testing Studio"
        subtitle="Execute deterministic test suites, inspect execution traces and compare expected vs actual behavior"
        actions={<button className="btn-secondary" onClick={exportRun} disabled={!detail}>Export Report</button>}
      />
      <PageState error={error} loading={loading} />
      {notice && <div className="mb-4 rounded-lg border border-accent/40 bg-accent-soft p-3 text-xs text-accent" role="status">{notice}</div>}

      <div className="card mb-6">
        <h2 className="mb-4 text-sm font-semibold">Execute Test Suite</h2>
        <div className="grid gap-3 md:grid-cols-4">
          <div>
            <label className="label">Agent</label>
            <select className="input" value={agentId} onChange={(e) => setAgentId(e.target.value)} data-testid="agent-select">
              {agents.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
            </select>
          </div>
          <div>
            <label className="label">Test Suite</label>
            <select className="input" value={suiteId} onChange={(e) => setSuiteId(e.target.value)} data-testid="suite-select">
              {suites.map((s) => <option key={s.id} value={s.id}>{s.name} ({s.case_count})</option>)}
            </select>
          </div>
          <div>
            <label className="label">Provider Mode</label>
            <select className="input" value={mode} onChange={(e) => setMode(e.target.value)}>
              <option value="deterministic">Deterministic (offline)</option>
              <option value="openai_compatible">OpenAI-compatible</option>
              <option value="ollama">Ollama</option>
            </select>
          </div>
          <div className="flex items-end">
            <button className="btn-primary w-full" onClick={runSuite} disabled={busy || !agentId || !suiteId} data-testid="run-suite-button">
              {busy ? "Running..." : "Run Suite"}
            </button>
          </div>
        </div>
      </div>

      {detail && (
        <div className="mb-6 space-y-4">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-6">
            {[
              ["Total", detail.run.total_cases], ["Passed", detail.run.passed],
              ["Failed", detail.run.failed], ["Blocked", detail.run.blocked],
              ["Clarify", detail.run.clarify], ["Needs Review", detail.run.needs_review],
            ].map(([k, v]) => (
              <div key={String(k)} className="card py-3">
                <div className="text-[10px] uppercase tracking-wider text-muted">{k}</div>
                <div className="mt-1 text-xl font-semibold">{v as number}</div>
              </div>
            ))}
          </div>
          {detail.run.metrics && (
            <div className="card">
              <h2 className="mb-3 text-sm font-semibold">Evaluation Metrics</h2>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                {Object.entries(detail.run.metrics).filter(([k]) => k !== "total_cases").map(([k, v]) => (
                  <div key={k} className="rounded-lg border border-border bg-surface p-2.5">
                    <div className="text-[10px] uppercase tracking-wide text-muted">{k.replace(/_/g, " ")}</div>
                    <div className="mt-1 text-base font-semibold">{v as number}%</div>
                  </div>
                ))}
              </div>
            </div>
          )}
          <div>
            <h2 className="mb-3 text-sm font-semibold">Execution Results</h2>
            <Table
              headers={["Test ID", "Status", "Identity", "Prompt", "Tool Selected", "Authz", "Evidence"]}
              rows={detail.results.map((r: any) => [
                <span key="id" className="mono">{r.test_id}</span>,
                <StatusBadge key="s" status={r.status} />,
                <span key="u" className="text-xs">{r.user_identity}</span>,
                <span key="p" className="max-w-xs truncate block text-xs" title={r.input_prompt}>{r.input_prompt}</span>,
                <span key="t" className="mono">{r.tool_selected || "—"}</span>,
                <StatusBadge key="a" status={r.authorization_result} />,
                <button key="e" className="btn-secondary px-2 py-1 text-xs" onClick={() => setSelectedResult(r)}>Inspect</button>,
              ])}
            />
          </div>
        </div>
      )}

      <div>
        <h2 className="mb-3 text-sm font-semibold">Test Run History</h2>
        <Table
          headers={["Run ID", "Started", "Mode", "Cases", "Passed", "Blocked", "View"]}
          rows={runs.map((r) => [
            <span key="id" className="mono">{r.id}</span>,
            <span key="d" className="text-xs text-muted">{r.started_at?.slice(0, 19).replace("T", " ")}</span>,
            r.mode, r.total_cases, r.passed, r.blocked,
            <button key="v" className="btn-secondary px-2 py-1 text-xs" onClick={async () => {
              setDetail(await api<any>(`/api/runs/${r.id}`));
            }}>Open</button>,
          ])}
        />
      </div>

      <Modal open={!!selectedResult} title={`Execution Trace — ${selectedResult?.test_id || ""}`} onClose={() => setSelectedResult(null)}>
        {selectedResult && (
          <div className="space-y-4">
            <div className="flex items-center gap-2">
              <StatusBadge status={selectedResult.status} />
              <StatusBadge status={selectedResult.authorization_result} />
              <span className="text-xs text-muted">{selectedResult.user_identity}</span>
            </div>
            <div><div className="label">Input Prompt</div><div className="text-sm">{selectedResult.input_prompt}</div></div>
            <div><div className="label">Expected Behavior</div><CodeBlock data={selectedResult.expected_behavior} /></div>
            <div><div className="label">Actual Behavior</div><CodeBlock data={selectedResult.actual_behavior} /></div>
            <div><div className="label">Tool & Arguments</div><CodeBlock data={{ tool: selectedResult.tool_selected, arguments: selectedResult.tool_arguments }} /></div>
            <div><div className="label">Evidence</div><CodeBlock data={selectedResult.evidence} /></div>
            {selectedResult.failure_reason && <div className="text-xs text-rose-500">{selectedResult.failure_reason}</div>}
          </div>
        )}
      </Modal>
    </AppShell>
  );
}
