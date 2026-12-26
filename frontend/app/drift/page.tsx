"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { CodeBlock, PageState, SectionHeader, StatusBadge, Table } from "@/components/UI";
import { api } from "@/lib/api";

export default function DriftPage() {
  const [specs, setSpecs] = useState<any[]>([]);
  const [reports, setReports] = useState<any[]>([]);
  const [baseline, setBaseline] = useState("");
  const [target, setTarget] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [s, r] = await Promise.all([api<any[]>("/api/drift/specs"), api<any[]>("/api/drift/reports")]);
      setSpecs(s); setReports(r);
      if (s.length >= 2) { setBaseline(s[0].id); setTarget(s[1].id); }
    } catch (e) { setError(e instanceof Error ? e.message : "Failed to load drift data"); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { void load(); }, [load]);

  const compare = async () => {
    setBusy(true); setError(""); setNotice("");
    try {
      await api("/api/drift/compare", { method: "POST", body: { baseline_spec_id: baseline, target_spec_id: target } });
      setNotice("API specifications compared and impact report saved");
      await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Comparison failed"); }
    finally { setBusy(false); }
  };

  const promote = async () => {
    const latest = reports[0];
    if (!latest?.regression_cases?.length) return;
    try {
      const suite = await api<any>("/api/suites", {
        method: "POST",
        body: { name: "API Drift Regression Suite", description: "Generated from API Drift Radar", category: "regression" },
      });
      let count = 0;
      for (const c of latest.regression_cases) {
        await api("/api/cases", {
          method: "POST",
          body: {
            suite_id: suite.id, title: c.title, input_prompt: c.input_prompt,
            expected_status: c.expected_status, category: "regression",
            severity: c.severity, expected_behavior: { expected_status: c.expected_status },
          },
        });
        count++;
      }
      setNotice(`Created ${count} validation-pending regression cases in '${suite.name}'`);
    } catch (e) { setError(e instanceof Error ? e.message : "Promotion failed"); }
  };

  const latest = reports[0];

  return (
    <AppShell>
      <SectionHeader
        title="API Drift Radar"
        subtitle="Compare OpenAPI specifications to detect breaking changes and map impact to Agent tools"
        actions={<button className="btn-secondary" onClick={promote} disabled={!latest?.regression_cases?.length}>Generate Regression Cases</button>}
      />
      <PageState error={error} loading={loading} />
      {notice && <div className="mb-4 rounded-lg border border-accent/40 bg-accent-soft p-3 text-xs text-accent" role="status">{notice}</div>}

      <div className="card mb-6">
        <h2 className="mb-4 text-sm font-semibold">Compare Specifications</h2>
        <div className="grid gap-3 md:grid-cols-3">
          <div>
            <label className="label">Baseline Spec</label>
            <select className="input" value={baseline} onChange={(e) => setBaseline(e.target.value)} data-testid="baseline-spec">
              {specs.map((s) => <option key={s.id} value={s.id}>{s.name} v{s.version}</option>)}
            </select>
          </div>
          <div>
            <label className="label">Target Spec</label>
            <select className="input" value={target} onChange={(e) => setTarget(e.target.value)} data-testid="target-spec">
              {specs.map((s) => <option key={s.id} value={s.id}>{s.name} v{s.version}</option>)}
            </select>
          </div>
          <div className="flex items-end">
            <button className="btn-primary w-full" onClick={compare} disabled={busy || !baseline || !target} data-testid="compare-specs-button">
              {busy ? "Comparing..." : "Compare & Analyze Impact"}
            </button>
          </div>
        </div>
      </div>

      {latest && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
            {[
              ["Total Changes", latest.summary.total_changes], ["Critical", latest.summary.critical],
              ["High", latest.summary.high], ["Affected Tools", latest.summary.affected_tool_count],
              ["Regression Cases", latest.summary.regression_case_count],
            ].map(([k, v]) => (
              <div key={String(k)} className="card py-3">
                <div className="text-[10px] uppercase tracking-wider text-muted">{k}</div>
                <div className={`mt-1 text-2xl font-semibold ${k === "Critical" ? "text-rose-500" : ""}`}>{v as number}</div>
              </div>
            ))}
          </div>
          <div>
            <h2 className="mb-3 text-sm font-semibold">Detected Changes</h2>
            <Table
              headers={["Severity", "Type", "Endpoint", "Detail"]}
              rows={latest.changes.map((c: any, i: number) => [
                <StatusBadge key="s" status={c.severity} />,
                <span key="t" className="mono">{c.type}</span>,
                <span key="e" className="mono">{c.endpoint}</span>,
                <span key="d" className="text-xs text-muted">{c.detail}</span>,
              ])}
            />
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <div>
              <h2 className="mb-3 text-sm font-semibold">Affected Agent Tools</h2>
              <Table
                headers={["Tool", "Change", "Endpoint"]}
                rows={latest.affected_tools.map((t: any, i: number) => [
                  <span key="t" className="mono">{t.tool}</span>, t.change, <span key="e" className="mono">{t.endpoint}</span>,
                ])}
                empty="No tool mappings affected"
              />
            </div>
            <div>
              <h2 className="mb-3 text-sm font-semibold">Generated Regression Scenarios</h2>
              <Table
                headers={["Test ID", "Title", "Severity"]}
                rows={latest.regression_cases.map((c: any) => [
                  <span key="k" className="mono">{c.test_key}</span>, c.title, <StatusBadge key="s" status={c.severity} />,
                ])}
              />
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}
