"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { CodeBlock, PageState, SectionHeader, StatusBadge, Table } from "@/components/UI";
import { api } from "@/lib/api";

export default function RagPage() {
  const [docs, setDocs] = useState<any[]>([]);
  const [audits, setAudits] = useState<any[]>([]);
  const [identities, setIdentities] = useState<any[]>([]);
  const [userEmail, setUserEmail] = useState("alice@northstar.demo");
  const [query, setQuery] = useState("employee payroll invoice customer policy");
  const [changePermission, setChangePermission] = useState(false);
  const [deleteKey, setDeleteKey] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      const [d, a, i] = await Promise.all([
        api<any[]>("/api/rag/documents"), api<any[]>("/api/rag/audits"), api<any[]>("/api/identity/identities"),
      ]);
      setDocs(d); setAudits(a); setIdentities(i);
    } catch (e) { setError(e instanceof Error ? e.message : "Failed to load RAG data"); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { void load(); }, [load]);

  const runAudit = async () => {
    setError(""); setNotice("");
    try {
      const res = await api<any>("/api/rag/audit", {
        method: "POST",
        body: {
          user_email: userEmail, query, change_permission: changePermission,
          delete_document_key: deleteKey || null,
        },
      });
      setNotice(`Audit ${res.status}: ${res.summary.passed}/${res.summary.checks} checks passed; ${res.summary.blocked_count} unauthorized candidates blocked`);
      await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Audit failed"); }
  };

  const latest = audits[0];

  return (
    <AppShell>
      <SectionHeader
        title="RAG Access Auditor"
        subtitle="Test user-based retrieval, tenant isolation, permission changes and deleted-document enforcement"
      />
      <PageState error={error} loading={loading} />
      {notice && <div className="mb-4 rounded-lg border border-accent/40 bg-accent-soft p-3 text-xs text-accent" role="status">{notice}</div>}

      <div className="card mb-6">
        <h2 className="mb-4 text-sm font-semibold">Run Retrieval Access Audit</h2>
        <div className="grid gap-3 md:grid-cols-4">
          <div>
            <label className="label">Simulated User</label>
            <select className="input" value={userEmail} onChange={(e) => setUserEmail(e.target.value)} data-testid="rag-user-select">
              {identities.map((i) => <option key={i.id} value={i.email}>{i.email}</option>)}
            </select>
          </div>
          <div>
            <label className="label">Query</label>
            <input className="input" value={query} onChange={(e) => setQuery(e.target.value)} />
          </div>
          <div>
            <label className="label">Verify Deleted Document</label>
            <select className="input" value={deleteKey} onChange={(e) => setDeleteKey(e.target.value)}>
              <option value="">None</option>
              {docs.filter((d) => !d.is_deleted).map((d) => <option key={d.id} value={d.doc_key}>{d.doc_key}</option>)}
            </select>
          </div>
          <div className="flex items-end gap-2">
            <label className="flex items-center gap-2 text-xs">
              <input type="checkbox" checked={changePermission} onChange={(e) => setChangePermission(e.target.checked)} />
              Elevate groups
            </label>
            <button className="btn-primary flex-1" onClick={runAudit} data-testid="run-rag-audit-button">Run Audit</button>
          </div>
        </div>
      </div>

      {latest && (
        <div className="mb-6">
          <h2 className="mb-3 text-sm font-semibold">Latest Audit Checks</h2>
          <Table
            headers={["Check", "Status", "Summary", "Document Keys"]}
            rows={latest.checks.map((c: any) => [
              <span key="c" className="mono">{c.check}</span>,
              <StatusBadge key="s" status={c.status} />,
              <span key="m" className="text-xs">{c.summary}</span>,
              <span key="d" className="mono text-xs">{(c.document_keys || c.blocked_keys || []).join(", ") || "—"}</span>,
            ])}
          />
        </div>
      )}

      <h2 className="mb-3 text-sm font-semibold">Indexed Document Metadata</h2>
      <p className="mb-3 text-xs text-muted">Document contents are never exposed in reports — only keys, ACLs and classification.</p>
      <Table
        headers={["Doc Key", "Title", "Tenant Scope", "Department", "Classification", "ACL", "State"]}
        rows={docs.map((d) => [
          <span key="k" className="mono">{d.doc_key}</span>, d.title, d.tenant_scope, d.department,
          <StatusBadge key="c" status={d.classification} />,
          <span key="a" className="mono text-xs">{d.acl.join(", ") || "public"}</span>,
          <StatusBadge key="s" status={d.is_deleted ? "DELETED" : "ACTIVE"} />,
        ])}
      />
    </AppShell>
  );
}
