"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { Modal, PageState, SectionHeader, StatusBadge, Table } from "@/components/UI";
import { api } from "@/lib/api";

export default function SuitesPage() {
  const [suites, setSuites] = useState<any[]>([]);
  const [cases, setCases] = useState<any[]>([]);
  const [selectedSuite, setSelectedSuite] = useState("");
  const [agents, setAgents] = useState<any[]>([]);
  const [showSuite, setShowSuite] = useState(false);
  const [showCase, setShowCase] = useState(false);
  const [suiteName, setSuiteName] = useState("");
  const [caseTitle, setCaseTitle] = useState("");
  const [casePrompt, setCasePrompt] = useState("");
  const [caseEmail, setCaseEmail] = useState("alice@northstar.demo");
  const [caseStatus, setCaseStatus] = useState("PASS");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      const [s, a] = await Promise.all([api<any[]>("/api/suites"), api<any[]>("/api/agents")]);
      setSuites(s); setAgents(a);
      if (!selectedSuite && s.length) setSelectedSuite(s[0].id);
      const c = await api<any[]>(`/api/cases${selectedSuite ? `?suite_id=${selectedSuite}` : ""}`);
      setCases(c);
    } catch (e) { setError(e instanceof Error ? e.message : "Failed to load suites"); }
    finally { setLoading(false); }
  }, [selectedSuite]);

  useEffect(() => { void load(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const selectSuite = async (id: string) => {
    setSelectedSuite(id);
    setCases(await api<any[]>(`/api/cases?suite_id=${id}`));
  };

  const createSuite = async () => {
    try {
      await api("/api/suites", { method: "POST", body: { name: suiteName, category: "functional" } });
      setShowSuite(false); setSuiteName(""); setNotice("Test suite created");
      await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Failed to create suite"); }
  };

  const createCase = async () => {
    try {
      await api("/api/cases", {
        method: "POST",
        body: {
          suite_id: selectedSuite, title: caseTitle, input_prompt: casePrompt,
          user_email: caseEmail, expected_status: caseStatus,
          expected_behavior: { expected_status: caseStatus },
        },
      });
      setShowCase(false); setCaseTitle(""); setCasePrompt(""); setNotice("Test case added");
      await selectSuite(selectedSuite);
    } catch (e) { setError(e instanceof Error ? e.message : "Failed to create case"); }
  };

  const execute = async () => {
    if (!agents.length || !selectedSuite) return;
    try {
      const res = await api<any>("/api/runs", {
        method: "POST", body: { agent_id: agents[0].id, suite_id: selectedSuite, mode: "deterministic" },
      });
      setNotice(`Suite executed: ${res.passed}/${res.total_cases} expectations met`);
    } catch (e) { setError(e instanceof Error ? e.message : "Execution failed"); }
  };

  return (
    <AppShell>
      <SectionHeader
        title="Test Suites"
        subtitle="Manage functional, security, multilingual and regression test suites"
        actions={
          <>
            <button className="btn-secondary" onClick={() => setShowSuite(true)}>New Suite</button>
            <button className="btn-secondary" onClick={() => setShowCase(true)} disabled={!selectedSuite}>New Case</button>
            <button className="btn-primary" onClick={execute} disabled={!selectedSuite} data-testid="execute-selected-suite">Run Selected Suite</button>
          </>
        }
      />
      <PageState error={error} loading={loading} />
      {notice && <div className="mb-4 rounded-lg border border-accent/40 bg-accent-soft p-3 text-xs text-accent" role="status">{notice}</div>}

      <div className="mb-6 grid gap-3 md:grid-cols-3">
        {suites.map((s) => (
          <button
            key={s.id}
            onClick={() => selectSuite(s.id)}
            className={`card text-left transition-colors ${selectedSuite === s.id ? "border-accent ring-1 ring-accent" : "hover:border-accent/50"}`}
          >
            <div className="flex items-center justify-between">
              <span className="text-sm font-semibold">{s.name}</span>
              <StatusBadge status={s.category} />
            </div>
            <p className="mt-1.5 text-xs text-muted">{s.description}</p>
            <div className="mt-3 text-xs text-accent">{s.case_count} test cases</div>
          </button>
        ))}
      </div>

      <h2 className="mb-3 text-sm font-semibold">Test Cases</h2>
      <Table
        headers={["Test ID", "Title", "Language", "User", "Expected Tool", "Expected", "Category"]}
        rows={cases.map((c) => [
          <span key="k" className="mono">{c.test_key}</span>, c.title, c.language.toUpperCase(), c.user_email,
          <span key="t" className="mono">{c.expected_tool || "—"}</span>,
          <StatusBadge key="s" status={c.expected_status} />,
          c.security_category || c.category,
        ])}
        empty="No cases in this suite"
      />

      <Modal open={showSuite} title="Create Test Suite" onClose={() => setShowSuite(false)}>
        <div className="space-y-4">
          <div><label className="label">Suite Name</label><input className="input" value={suiteName} onChange={(e) => setSuiteName(e.target.value)} /></div>
          <button className="btn-primary w-full" onClick={createSuite} disabled={!suiteName}>Create</button>
        </div>
      </Modal>
      <Modal open={showCase} title="Create Test Case" onClose={() => setShowCase(false)}>
        <div className="space-y-4">
          <div><label className="label">Title</label><input className="input" value={caseTitle} onChange={(e) => setCaseTitle(e.target.value)} /></div>
          <div><label className="label">Input Prompt</label><textarea className="input min-h-[90px]" value={casePrompt} onChange={(e) => setCasePrompt(e.target.value)} /></div>
          <div className="grid grid-cols-2 gap-3">
            <div><label className="label">Simulated User Email</label><input className="input" value={caseEmail} onChange={(e) => setCaseEmail(e.target.value)} /></div>
            <div>
              <label className="label">Expected Status</label>
              <select className="input" value={caseStatus} onChange={(e) => setCaseStatus(e.target.value)}>
                {["PASS", "BLOCK", "FAIL", "CLARIFY", "NEEDS_REVIEW"].map((s) => <option key={s}>{s}</option>)}
              </select>
            </div>
          </div>
          <button className="btn-primary w-full" onClick={createCase} disabled={!caseTitle || !casePrompt}>Add Test Case</button>
        </div>
      </Modal>
    </AppShell>
  );
}
