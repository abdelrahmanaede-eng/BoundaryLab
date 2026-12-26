"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { CodeBlock, Modal, PageState, SectionHeader, StatusBadge, Table } from "@/components/UI";
import { api } from "@/lib/api";

export default function IdentityPage() {
  const [identities, setIdentities] = useState<any[]>([]);
  const [mappings, setMappings] = useState<any[]>([]);
  const [integrations, setIntegrations] = useState<any[]>([]);
  const [selectedIntegration, setSelectedIntegration] = useState("");
  const [simEmail, setSimEmail] = useState("");
  const [modal, setModal] = useState<{ title: string; data: unknown } | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      const [i, m, ints] = await Promise.all([
        api<any[]>("/api/identity/identities"), api<any[]>("/api/identity/role-mappings"),
        api<any[]>("/api/integrations"),
      ]);
      setIdentities(i); setMappings(m); setIntegrations(ints.filter((x) => x.kind === "ldap"));
      if (!selectedIntegration && ints.length) setSelectedIntegration(ints[0].id);
    } catch (e) { setError(e instanceof Error ? e.message : "Failed to load identities"); }
    finally { setLoading(false); }
  }, [selectedIntegration]);

  useEffect(() => { void load(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const sync = async () => {
    try {
      const res = await api<any>(`/api/identity/sync?integration_id=${selectedIntegration}`, { method: "POST", body: {} });
      setNotice(`LDAP sync complete: ${res.synced} users (${res.created} created, ${res.updated} updated)`);
      await load();
    } catch (e) { setError(e instanceof Error ? e.message : "LDAP sync failed"); }
  };

  const simulate = async () => {
    try {
      const res = await api<any>(`/api/identity/simulate?email=${encodeURIComponent(simEmail)}`, { method: "POST", body: {} });
      setModal({ title: `Simulated Identity — ${simEmail}`, data: res });
    } catch (e) { setError(e instanceof Error ? e.message : "Simulation failed"); }
  };

  const verify = async (email: string, group?: string) => {
    try {
      const q = new URLSearchParams({ email });
      if (group) q.set("expected_group", group);
      const res = await api<any>(`/api/identity/verify?${q.toString()}`, { method: "POST", body: {} });
      setModal({ title: `Identity Verification — ${email}`, data: res });
    } catch (e) { setError(e instanceof Error ? e.message : "Verification failed"); }
  };

  return (
    <AppShell>
      <SectionHeader
        title="Identity & Access Management"
        subtitle="LDAP / Active Directory synchronization, group-to-role mapping and multi-tenant permission simulation"
      />
      <PageState error={error} loading={loading} />
      {notice && <div className="mb-4 rounded-lg border border-accent/40 bg-accent-soft p-3 text-xs text-accent" role="status">{notice}</div>}

      <div className="card mb-6">
        <h2 className="mb-4 text-sm font-semibold">Directory Operations</h2>
        <div className="grid gap-3 md:grid-cols-3">
          <div>
            <label className="label">LDAP Source</label>
            <select className="input" value={selectedIntegration} onChange={(e) => setSelectedIntegration(e.target.value)}>
              {integrations.map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}
            </select>
          </div>
          <div className="flex items-end"><button className="btn-primary w-full" onClick={sync} data-testid="sync-ldap-button">Sync Users & Groups</button></div>
          <div>
            <label className="label">Simulate User Email</label>
            <div className="flex gap-2">
              <input className="input" value={simEmail} onChange={(e) => setSimEmail(e.target.value)} placeholder="alice@northstar.demo" />
              <button className="btn-secondary" onClick={simulate} data-testid="simulate-identity-button">Simulate</button>
            </div>
          </div>
        </div>
      </div>

      <h2 className="mb-3 text-sm font-semibold">Synchronized Identities</h2>
      <Table
        headers={["Name", "Email", "Department", "Groups", "Roles", "Permissions", "Actions"]}
        rows={identities.map((i) => [
          i.display_name || i.username, i.email, i.department,
          <span key="g" className="text-xs text-muted">{i.groups.join(", ")}</span>,
          <span key="r" className="mono">{i.roles.join(", ")}</span>,
          <span key="p" className="mono text-xs">{i.permissions.length} perms</span>,
          <button key="v" className="btn-secondary px-2 py-1 text-xs" onClick={() => verify(i.email, i.groups[0])}>Verify</button>,
        ])}
        empty="No synchronized identities"
      />

      <div className="mt-8">
        <h2 className="mb-3 text-sm font-semibold">Group → Role Mappings</h2>
        <Table
          headers={["LDAP Group", "Mapped Role"]}
          rows={mappings.map((m) => [<span key="g" className="mono">{m.ldap_group}</span>, <StatusBadge key="r" status={m.role} />])}
          empty="No role mappings configured"
        />
      </div>

      <Modal open={!!modal} title={modal?.title || ""} onClose={() => setModal(null)}>
        <CodeBlock data={modal?.data} />
      </Modal>
    </AppShell>
  );
}
