"use client";

import React from "react";

export function StatusBadge({ status }: { status: string }) {
  const s = (status || "").toUpperCase();
  const map: Record<string, string> = {
    PASS: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border-emerald-500/30",
    ALLOW: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border-emerald-500/30",
    HEALTHY: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border-emerald-500/30",
    APPROVED: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border-emerald-500/30",
    COMPLETED: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border-emerald-500/30",
    FAIL: "bg-rose-500/15 text-rose-600 dark:text-rose-400 border-rose-500/30",
    BLOCK: "bg-rose-500/15 text-rose-600 dark:text-rose-400 border-rose-500/30",
    DENY: "bg-rose-500/15 text-rose-600 dark:text-rose-400 border-rose-500/30",
    CRITICAL: "bg-rose-500/15 text-rose-600 dark:text-rose-400 border-rose-500/30",
    UNHEALTHY: "bg-rose-500/15 text-rose-600 dark:text-rose-400 border-rose-500/30",
    REJECTED: "bg-rose-500/15 text-rose-600 dark:text-rose-400 border-rose-500/30",
    NEEDS_REVIEW: "bg-amber-500/15 text-amber-600 dark:text-amber-400 border-amber-500/30",
    PENDING: "bg-amber-500/15 text-amber-600 dark:text-amber-400 border-amber-500/30",
    MEDIUM: "bg-amber-500/15 text-amber-600 dark:text-amber-400 border-amber-500/30",
    CLARIFY: "bg-sky-500/15 text-sky-600 dark:text-sky-400 border-sky-500/30",
    LOW: "bg-sky-500/15 text-sky-600 dark:text-sky-400 border-sky-500/30",
    INFO: "bg-sky-500/15 text-sky-600 dark:text-sky-400 border-sky-500/30",
    MOCK: "bg-violet-500/15 text-violet-600 dark:text-violet-400 border-violet-500/30",
    LIVE: "bg-indigo-500/15 text-indigo-600 dark:text-indigo-400 border-indigo-500/30",
  };
  return (
    <span className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[10px] font-semibold tracking-wide ${map[s] || "border-border bg-surface text-muted"}`}>
      {s.replace(/_/g, " ")}
    </span>
  );
}

export function StatCard({ label, value, hint, tone = "default" }: {
  label: string; value: string | number; hint?: string; tone?: "default" | "danger" | "success";
}) {
  const valueClass = tone === "danger" ? "text-rose-500" : tone === "success" ? "text-emerald-500" : "text-ink";
  return (
    <div className="card" data-testid={`stat-${label.toLowerCase().replace(/\s+/g, "-")}`}>
      <div className="text-[11px] font-semibold uppercase tracking-wider text-muted">{label}</div>
      <div className={`mt-2 text-3xl font-semibold tracking-tight ${valueClass}`}>{value}</div>
      {hint && <div className="mt-1 text-xs text-muted">{hint}</div>}
    </div>
  );
}

export function SectionHeader({ title, subtitle, actions }: {
  title: string; subtitle?: string; actions?: React.ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
      <div>
        <h1 className="page-title">{title}</h1>
        {subtitle && <p className="page-subtitle">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function PageState({ error, loading, empty }: { error?: string | null; loading?: boolean; empty?: string }) {
  if (loading) return <div className="card text-sm text-muted" role="status">Loading data...</div>;
  if (error) return <div className="card border-rose-500/40 text-sm text-rose-500" role="alert">{error}</div>;
  if (empty) return <div className="card text-sm text-muted">{empty}</div>;
  return null;
}

export function Table({ headers, rows, empty }: {
  headers: string[]; rows: React.ReactNode[][]; empty?: string;
}) {
  if (!rows.length) return <div className="card text-sm text-muted">{empty || "No records available"}</div>;
  return (
    <div className="card overflow-x-auto p-0 scrollbar-thin">
      <table className="w-full border-collapse">
        <thead className="border-b border-border bg-surface/60">
          <tr>{headers.map((h) => <th key={h} className="th">{h}</th>)}</tr>
        </thead>
        <tbody className="divide-y divide-border">
          {rows.map((row, idx) => (
            <tr key={idx} className="hover:bg-accent-soft/40">{row.map((cell, ci) => <td key={ci} className="td">{cell}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Modal({ open, title, onClose, children }: {
  open: boolean; title: string; onClose: () => void; children: React.ReactNode;
}) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4" role="dialog" aria-modal="true">
      <div className="card w-full max-w-2xl max-h-[85vh] overflow-y-auto scrollbar-thin">
        <div className="mb-4 flex items-center justify-between border-b border-border pb-3">
          <h2 className="text-base font-semibold">{title}</h2>
          <button onClick={onClose} className="btn-secondary px-2 py-1 text-xs" aria-label="Close">✕</button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function CodeBlock({ data }: { data: unknown }) {
  return (
    <pre className="overflow-x-auto rounded-lg border border-border bg-surface p-3 mono text-ink scrollbar-thin">
      {typeof data === "string" ? data : JSON.stringify(data, null, 2)}
    </pre>
  );
}
