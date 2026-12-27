"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { AppShell } from "@/components/AppShell";
import { PageState, SectionHeader, StatCard, StatusBadge, Table } from "@/components/UI";
import { api } from "@/lib/api";

type Overview = {
  metrics: Record<string, number>;
  recent_runs: any[];
  integration_health: any[];
  security_trend: any[];
  findings_by_category: { category: string; count: number }[];
  findings_by_severity: { severity: string; count: number }[];
  latest_failures: any[];
};

export default function OverviewPage() {
  const [data, setData] = useState<Overview | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api<Overview>("/api/dashboard/overview")
      .then(setData)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  const m = data?.metrics || {};

  return (
    <AppShell>
      <SectionHeader
        title="Overview"
        subtitle="Live security posture and reliability signals from your AI Agent test executions"
        actions={<Link href="/agent-testing" className="btn-primary">Run Tests</Link>}
      />
      <PageState error={error} loading={loading} />
      {data && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4 xl:grid-cols-6">
            <StatCard label="Total Agents" value={m.total_agents ?? 0} />
            <StatCard label="Total Integrations" value={m.total_integrations ?? 0} />
            <StatCard label="Test Runs" value={m.test_runs ?? 0} />
            <StatCard label="Total Tests" value={m.total_tests ?? 0} />
            <StatCard label="Security Findings" value={m.security_findings ?? 0} />
            <StatCard label="Critical Vulnerabilities" value={m.critical_vulnerabilities ?? 0} tone="danger" />
          </div>

          {(m.critical_vulnerabilities ?? 0) > 0 && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-500/50 bg-rose-500/10 px-5 py-3">
              <div className="text-sm text-rose-500">
                <strong>{m.critical_vulnerabilities} open Critical findings</strong> are evidence from <strong>intentional demo attack simulations</strong> (prompt injection, cross-tenant, privilege escalation) and deliberately over-privileged demo identities. BoundaryLab&apos;s deterministic policy blocked them — they are test fixtures, not vulnerabilities in BoundaryLab itself.
              </div>
              <Link href="/security" className="btn-secondary border-rose-500/40 text-xs text-rose-500">Open Security Center</Link>
            </div>
          )}

          <div className="grid gap-4 md:grid-cols-3">
            <StatCard label="Execution Success" value={`${m.execution_success_rate ?? 0}%`} hint="Executions completed with a valid decision (no errors)" tone="success" />
            <StatCard label="Expectation Match" value={`${m.expectation_match_rate ?? 0}%`} hint="Observed status matched the declared expected status" />
            <StatCard label="Security Compliance" value={`${m.security_compliance_rate ?? 0}%`} hint={`${m.security_cases_evaluated ?? 0} attack scenarios blocked with evidence`} tone="danger" />
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <div className="card">
              <h2 className="mb-1 text-sm font-semibold">Security Trend</h2>
              <p className="mb-4 text-xs text-muted">Expectation match rate per executed test run</p>
              {data.security_trend.length ? (
                <div className="h-60">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={data.security_trend} margin={{ top: 5, right: 10, left: -20, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                      <XAxis dataKey="date" tick={{ fontSize: 10, fill: "var(--muted)" }} />
                      <YAxis tick={{ fontSize: 10, fill: "var(--muted)" }} />
                      <Tooltip contentStyle={{ background: "var(--panel)", border: "1px solid var(--border)", fontSize: 12 }} />
                      <Area type="monotone" dataKey="expectation_match_rate" name="Expectation Match %" stroke="#38bdf8" fill="#38bdf8" fillOpacity={0.15} />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              ) : <div className="text-sm text-muted">No test runs yet. Load the demo environment.</div>}
            </div>
            <div className="card">
              <h2 className="mb-1 text-sm font-semibold">Open Findings by Severity</h2>
              <p className="mb-4 text-xs text-muted">Critical and High findings are prioritised for triage</p>
              <div className="flex flex-wrap gap-2">
                {["critical", "high", "medium", "low"].map((sev) => {
                  const count = data.findings_by_severity.find((s) => s.severity === sev)?.count ?? 0;
                  return (
                    <div key={sev} className={`rounded-lg border px-3 py-2 ${sev === "critical" ? "border-rose-500/50 bg-rose-500/10" : "border-border bg-surface"}`}>
                      <div className="text-[10px] uppercase tracking-wider text-muted">{sev}</div>
                      <div className={`text-xl font-semibold ${sev === "critical" ? "text-rose-500" : ""}`}>{count}</div>
                    </div>
                  );
                })}
              </div>
            </div>
            <div className="card lg:col-span-2">
              <h2 className="mb-1 text-sm font-semibold">Findings by Category</h2>
              <p className="mb-4 text-xs text-muted">Open findings generated from deterministic security rules</p>
              {data.findings_by_category.length ? (
                <div className="h-60">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={data.findings_by_category.slice(0, 8)} margin={{ top: 5, right: 10, left: -20, bottom: 40 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                      <XAxis dataKey="category" tick={{ fontSize: 9, fill: "var(--muted)" }} angle={-30} textAnchor="end" interval={0} />
                      <YAxis tick={{ fontSize: 10, fill: "var(--muted)" }} />
                      <Tooltip contentStyle={{ background: "var(--panel)", border: "1px solid var(--border)", fontSize: 12 }} />
                      <Bar dataKey="count" name="Findings" fill="#f43f5e" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : <div className="text-sm text-muted">No findings yet.</div>}
            </div>
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <div>
              <h2 className="mb-3 text-sm font-semibold">Recent Test Runs</h2>
              <Table
                headers={["Run", "Cases", "Passed", "Blocked", "Mode"]}
                rows={data.recent_runs.map((r) => [
                  <span key="id" className="mono">{r.id.slice(0, 10)}</span>,
                  r.total_cases, r.passed, r.blocked, <StatusBadge key="m" status={r.mode} />,
                ])}
                empty="No test runs recorded"
              />
            </div>
            <div>
              <h2 className="mb-3 text-sm font-semibold">Integration Health</h2>
              <Table
                headers={["Integration", "Kind", "Mode", "Status", "Latency"]}
                rows={data.integration_health.map((i) => [
                  i.name, i.kind, <StatusBadge key="mode" status={i.mode} />,
                  <StatusBadge key="status" status={i.status} />,
                  <span key="lat" className="mono">{i.health?.latency_ms ?? "—"} ms</span>,
                ])}
                empty="No integrations configured"
              />
            </div>
          </div>

          <div>
            <h2 className="mb-3 text-sm font-semibold">Latest Failures & Blocks</h2>
            <Table
              headers={["Test ID", "Status", "Tool", "User Identity", "Reason"]}
              rows={data.latest_failures.map((f) => [
                <span key="t" className="mono">{f.test_id}</span>,
                <StatusBadge key="s" status={f.status} />,
                <span key="tool" className="mono">{f.tool_selected || "—"}</span>,
                f.user_identity,
                <span key="r" className="text-xs text-muted">{f.failure_reason || "Policy blocked"}</span>,
              ])}
              empty="No failures recorded"
            />
          </div>
        </div>
      )}
    </AppShell>
  );
}
