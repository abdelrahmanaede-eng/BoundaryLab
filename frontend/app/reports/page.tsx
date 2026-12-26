"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { PageState, SectionHeader, Table } from "@/components/UI";
import { api, downloadText } from "@/lib/api";

export default function ReportsPage() {
  const [reports, setReports] = useState<any[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try { setReports(await api<any[]>("/api/reports")); }
    catch (e) { setError(e instanceof Error ? e.message : "Failed to load reports"); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { void load(); }, [load]);

  const exportReport = async (kind: string, fmt: string) => {
    setError(""); setNotice("");
    try {
      const mime = fmt === "json" ? "application/json" : fmt === "csv" ? "text/csv" : "text/markdown";
      const ext = fmt === "markdown" ? "md" : fmt;
      const content = await api<string>(`/api/reports/export?kind=${kind}&fmt=${fmt}`, { raw: true });
      downloadText(`boundarylab-${kind}-report.${ext}`, content, mime);
      setNotice(`Exported ${kind} report (${fmt})`);
      await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Export failed"); }
  };

  return (
    <AppShell>
      <SectionHeader
        title="Reports & Exports"
        subtitle="Export security findings, execution results and integration posture in JSON, CSV or Markdown"
      />
      <PageState error={error} loading={loading} />
      {notice && <div className="mb-4 rounded-lg border border-accent/40 bg-accent-soft p-3 text-xs text-accent" role="status">{notice}</div>}

      <div className="grid gap-4 md:grid-cols-3">
        {["findings", "runs", "integrations"].map((kind) => (
          <div key={kind} className="card">
            <h2 className="mb-1 text-sm font-semibold capitalize">{kind} Report</h2>
            <p className="mb-4 text-xs text-muted">Download a snapshot of current {kind} data.</p>
            <div className="flex gap-2">
              {["json", "csv", "markdown"].map((fmt) => (
                <button key={fmt} className="btn-secondary flex-1 text-xs" onClick={() => exportReport(kind, fmt)}
                        data-testid={`export-${kind}-${fmt}`}>{fmt}</button>
              ))}
            </div>
          </div>
        ))}
      </div>

      <div className="mt-8">
        <h2 className="mb-3 text-sm font-semibold">Generated Report History</h2>
        <Table
          headers={["Title", "Type", "Format", "Created"]}
          rows={reports.map((r) => [
            r.title, r.report_type, r.format.toUpperCase(),
            <span key="d" className="text-xs text-muted">{r.created_at?.slice(0, 19).replace("T", " ")}</span>,
          ])}
          empty="No reports exported yet"
        />
      </div>
    </AppShell>
  );
}
