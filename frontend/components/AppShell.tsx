"use client";

import React, { useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity, BookOpen, Bot, Building2, FileBarChart2, FileWarning, GitCompareArrows,
  KeyRound, LayoutDashboard, LogOut, Menu, Moon, RefreshCw, ShieldAlert,
  Sun, Users, X,
} from "lucide-react";
import { useAuth } from "./AuthProvider";
import { useTheme } from "./ThemeProvider";
import { api } from "@/lib/api";

export const NAV_ITEMS = [
  { href: "/overview", label: "Overview", icon: LayoutDashboard },
  { href: "/agent-testing", label: "Agent Testing", icon: Bot },
  { href: "/security", label: "Security Center", icon: ShieldAlert },
  { href: "/integrations", label: "Integrations", icon: Building2 },
  { href: "/identity", label: "Identity & Access", icon: KeyRound },
  { href: "/drift", label: "API Drift Radar", icon: GitCompareArrows },
  { href: "/trace2test", label: "Trace2Test", icon: RefreshCw },
  { href: "/rag", label: "RAG Auditor", icon: FileWarning },
  { href: "/suites", label: "Test Suites", icon: Activity },
  { href: "/reports", label: "Reports", icon: FileBarChart2 },
  { href: "/settings", label: "Settings", icon: Users },
  { href: "/docs", label: "Documentation", icon: BookOpen },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const { auth, loading, logout, refresh } = useAuth();
  const { theme, toggle } = useTheme();
  const pathname = usePathname();
  const router = useRouter();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [loadingDemo, setLoadingDemo] = useState(false);
  const [demoMessage, setDemoMessage] = useState("");

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-muted">
        Loading BoundaryLab...
      </div>
    );
  }

  if (!auth) {
    router.replace("/");
    return null;
  }

  const handleDemo = async () => {
    setLoadingDemo(true);
    setDemoMessage("");
    try {
      const res = await api<{ status: string; test_runs: number }>("/api/demo/load", { method: "POST" });
      setDemoMessage(`Demo loaded: ${res.test_runs} real test runs generated`);
      await refresh();
    } catch (e) {
      setDemoMessage(e instanceof Error ? e.message : "Failed to load demo");
    } finally {
      setLoadingDemo(false);
    }
  };

  const nav = (
    <nav className="flex flex-1 flex-col gap-0.5 px-3 py-4" aria-label="Main navigation">
      {NAV_ITEMS.map((item) => {
        const Icon = item.icon;
        const active = pathname === item.href;
        return (
          <Link
            key={item.href}
            href={item.href}
            onClick={() => setMobileOpen(false)}
            data-testid={`nav-${item.href.slice(1)}`}
            className={`flex items-center gap-3 rounded-lg px-3 py-2 text-[13px] font-medium transition-colors ${
              active
                ? "bg-accent-soft text-accent"
                : "text-muted hover:bg-panel hover:text-ink"
            }`}
          >
            <Icon size={16} strokeWidth={1.8} />
            <span>{item.label}</span>
          </Link>
        );
      })}
    </nav>
  );

  return (
    <div className="flex min-h-screen">
      <aside className="hidden w-64 shrink-0 flex-col border-r border-border bg-panel lg:flex">
        <Link href="/overview" className="flex items-center gap-2.5 border-b border-border px-5 py-4">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-accent text-white font-bold text-sm">B</span>
          <div>
            <div className="text-sm font-semibold tracking-tight">BoundaryLab</div>
            <div className="text-[10px] uppercase tracking-widest text-muted">AI Security Platform</div>
          </div>
        </Link>
        {nav}
        <div className="border-t border-border p-3">
          <div className="mb-2 rounded-lg border border-border bg-surface p-2.5 text-[11px] text-muted">
            <div className="font-semibold text-ink">Demo Environment</div>
            <div className="mt-0.5">One-click real test data</div>
            <button
              onClick={handleDemo}
              disabled={loadingDemo}
              data-testid="load-demo-button"
              className="btn-primary mt-2 w-full py-1.5 text-xs"
            >
              {loadingDemo ? "Loading..." : "Load Demo Environment"}
            </button>
            {demoMessage && <div className="mt-1.5 text-[11px] text-accent" role="status">{demoMessage}</div>}
          </div>
        </div>
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="w-64 bg-panel border-r border-border flex flex-col">
            <div className="flex items-center justify-between border-b border-border px-4 py-4">
              <span className="font-semibold">BoundaryLab</span>
              <button onClick={() => setMobileOpen(false)} aria-label="Close menu"><X size={18} /></button>
            </div>
            {nav}
          </div>
          <div className="flex-1 bg-black/50" onClick={() => setMobileOpen(false)} />
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 items-center justify-between border-b border-border bg-panel px-4 sm:px-6">
          <div className="flex items-center gap-3">
            <button className="lg:hidden" onClick={() => setMobileOpen(true)} aria-label="Open menu">
              <Menu size={18} />
            </button>
            <span className="text-sm font-medium truncate">{NAV_ITEMS.find((n) => n.href === pathname)?.label || "BoundaryLab"}</span>
          </div>
          <div className="flex items-center gap-2 sm:gap-3">
            <button onClick={toggle} className="btn-secondary px-2 py-1.5" aria-label="Toggle theme" data-testid="theme-toggle">
              {theme === "dark" ? <Sun size={15} /> : <Moon size={15} />}
            </button>
            <div className="hidden text-right sm:block">
              <div className="text-xs font-medium">{auth.user.full_name}</div>
              <div className="text-[10px] uppercase tracking-wide text-muted">{auth.user.role}</div>
            </div>
            <button
              onClick={async () => { await logout(); router.push("/"); }}
              className="btn-secondary px-2 py-1.5"
              aria-label="Log out"
              data-testid="logout-button"
            >
              <LogOut size={15} />
            </button>
          </div>
        </header>
        <main className="flex-1 p-4 sm:p-6 lg:p-8">{children}</main>
      </div>
    </div>
  );
}
