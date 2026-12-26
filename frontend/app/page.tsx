"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { ShieldCheck } from "lucide-react";
import { useAuth } from "@/components/AuthProvider";
import { api } from "@/lib/api";

export default function LoginPage() {
  const { login, auth } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("admin@northstar.demo");
  const [password, setPassword] = useState("DemoAdmin123!");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [demoBusy, setDemoBusy] = useState(false);

  if (auth) {
    router.replace("/overview");
    return null;
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await login(email, password);
      router.push("/overview");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setBusy(false);
    }
  };

  const handleDemo = async () => {
    setDemoBusy(true);
    setError("");
    try {
      await api("/api/demo/load", { method: "POST" });
      await login("admin@northstar.demo", "DemoAdmin123!");
      router.push("/overview");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to initialize demo");
    } finally {
      setDemoBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center p-4">
      <div className="w-full max-w-md">
        <div className="mb-8 text-center">
          <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-xl bg-accent text-white">
            <ShieldCheck size={24} />
          </div>
          <h1 className="text-2xl font-semibold tracking-tight">BoundaryLab</h1>
          <p className="mt-1 text-sm text-muted">Test Your AI Agent Before It Tests Your Production.</p>
        </div>
        <div className="card">
          <h2 className="mb-5 text-base font-semibold">Sign in to your workspace</h2>
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="label" htmlFor="email">Email</label>
              <input id="email" type="email" className="input" value={email}
                     onChange={(e) => setEmail(e.target.value)} required />
            </div>
            <div>
              <label className="label" htmlFor="password">Password</label>
              <input id="password" type="password" className="input" value={password}
                     onChange={(e) => setPassword(e.target.value)} required />
            </div>
            {error && <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-2.5 text-xs text-rose-500" role="alert">{error}</div>}
            <button className="btn-primary w-full" type="submit" disabled={busy} data-testid="login-button">
              {busy ? "Signing in..." : "Sign in"}
            </button>
          </form>
          <div className="mt-5 border-t border-border pt-4">
            <button className="btn-secondary w-full" onClick={handleDemo} disabled={demoBusy} data-testid="login-demo-button">
              {demoBusy ? "Initializing..." : "Load Demo Environment & Sign In"}
            </button>
            <p className="mt-3 text-center text-[11px] text-muted">
              Demo: admin@northstar.demo / DemoAdmin123! · alice@northstar.demo / DemoUser123!
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
