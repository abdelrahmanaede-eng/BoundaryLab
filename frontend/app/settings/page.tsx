"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { CodeBlock, PageState, SectionHeader, Table } from "@/components/UI";
import { api } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";
import { useTheme } from "@/components/ThemeProvider";

export default function SettingsPage() {
  const { auth, refresh } = useAuth();
  const { theme, toggle } = useTheme();
  const [users, setUsers] = useState<any[]>([]);
  const [logs, setLogs] = useState<any[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState("engineer");

  const load = useCallback(async () => {
    try {
      const [u, l] = await Promise.all([api<any[]>("/api/users"), api<any[]>("/api/audit-logs?limit=25")]);
      setUsers(u); setLogs(l);
    } catch (e) { setError(e instanceof Error ? e.message : "Failed to load settings"); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { void load(); }, [load]);

  const createUser = async () => {
    try {
      await api("/api/users", { method: "POST", body: { email, full_name: name, password, role } });
      setNotice(`User ${email} created`);
      setEmail(""); setName(""); setPassword("");
      await load();
    } catch (e) { setError(e instanceof Error ? e.message : "User creation failed"); }
  };

  const reloadDemo = async () => {
    try {
      const res = await api<any>("/api/demo/load", { method: "POST", body: {} });
      setNotice(`Demo reloaded: ${res.test_runs} test runs, ${res.security_findings} findings`);
      await refresh();
      await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Demo reload failed"); }
  };

  return (
    <AppShell>
      <SectionHeader
        title="Settings"
        subtitle="Workspace preferences, user accounts, RBAC permissions and audit log"
        actions={<button className="btn-secondary" onClick={reloadDemo} data-testid="settings-reload-demo">Reload Demo Environment</button>}
      />
      <PageState error={error} loading={loading} />
      {notice && <div className="mb-4 rounded-lg border border-accent/40 bg-accent-soft p-3 text-xs text-accent" role="status">{notice}</div>}

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="card">
          <h2 className="mb-3 text-sm font-semibold">Current Session</h2>
          <CodeBlock data={auth?.user} />
          <div className="mt-4 flex items-center justify-between">
            <span className="text-xs text-muted">Interface theme: {theme}</span>
            <button className="btn-secondary text-xs" onClick={toggle}>Toggle Theme</button>
          </div>
        </div>
        <div className="card">
          <h2 className="mb-3 text-sm font-semibold">Role Permission Matrix</h2>
          <CodeBlock data={auth?.roles} />
        </div>
      </div>

      <div className="mt-8">
        <h2 className="mb-3 text-sm font-semibold">Workspace Users</h2>
        <Table
          headers={["Name", "Email", "Role", "Department", "Active"]}
          rows={users.map((u) => [u.full_name, u.email, u.role, u.department, u.is_active ? "Yes" : "No"])}
        />
        <div className="card mt-4">
          <h3 className="mb-3 text-sm font-semibold">Add User</h3>
          <div className="grid gap-3 md:grid-cols-5">
            <input className="input" placeholder="Full name" value={name} onChange={(e) => setName(e.target.value)} />
            <input className="input" placeholder="Email" value={email} onChange={(e) => setEmail(e.target.value)} />
            <input className="input" type="password" placeholder="Password (min 8)" value={password} onChange={(e) => setPassword(e.target.value)} />
            <select className="input" value={role} onChange={(e) => setRole(e.target.value)}>
              {["engineer", "security_lead", "admin", "viewer"].map((r) => <option key={r}>{r}</option>)}
            </select>
            <button className="btn-primary" onClick={createUser} disabled={!email || !name || password.length < 8}>Create User</button>
          </div>
        </div>
      </div>

      <div className="mt-8">
        <h2 className="mb-3 text-sm font-semibold">Audit Log</h2>
        <Table
          headers={["Timestamp", "Actor", "Action", "Resource", "Detail"]}
          rows={logs.map((l) => [
            <span key="t" className="mono text-xs">{l.created_at?.slice(0, 19).replace("T", " ")}</span>,
            l.actor_email || "anonymous", <span key="a" className="mono">{l.action}</span>,
            <span key="r" className="mono">{l.resource_type}</span>,
            <span key="d" className="text-xs text-muted">{l.detail_json?.slice(0, 100)}</span>,
          ])}
        />
      </div>
    </AppShell>
  );
}
