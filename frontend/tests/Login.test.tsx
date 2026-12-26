import React from "react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import LoginPage from "@/app/page";
import { AuthProvider } from "@/components/AuthProvider";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, replace: vi.fn() }) }));

describe("Login page", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: false, status: 401, json: async () => ({ detail: "Authentication required" }),
    }));
    push.mockClear();
  });

  it("renders login form and demo button", () => {
    render(<AuthProvider><LoginPage /></AuthProvider>);
    expect(screen.getByLabelText("Email")).toBeInTheDocument();
    expect(screen.getByLabelText("Password")).toBeInTheDocument();
    expect(screen.getByTestId("login-button")).toBeInTheDocument();
    expect(screen.getByTestId("login-demo-button")).toBeInTheDocument();
  });

  it("shows validation error for invalid credentials", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: false, status: 401, json: async () => ({ detail: "Invalid email or password" }),
    }));
    render(<AuthProvider><LoginPage /></AuthProvider>);
    fireEvent.click(screen.getByTestId("login-button"));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Invalid email or password"));
  });

  it("loads demo and signs in", async () => {
    const calls: string[] = [];
    vi.stubGlobal("fetch", vi.fn().mockImplementation((url: string) => {
      calls.push(url);
      if (url === "/api/demo/load") return Promise.resolve({ ok: true, json: async () => ({ status: "loaded" }) });
      if (url === "/api/auth/login") return Promise.resolve({ ok: true, json: async () => ({ csrf_token: "csrf" }) });
      if (url === "/api/auth/me") return Promise.resolve({
        ok: true,
        json: async () => ({ user: { id: "1", email: "admin@northstar.demo", full_name: "Admin", role: "platform_admin", tenant_id: "t1", department: "Platform", permissions: [] }, tenants: [], roles: {} }),
      });
      return Promise.resolve({ ok: true, json: async () => ({}) });
    }));
    render(<AuthProvider><LoginPage /></AuthProvider>);
    fireEvent.click(screen.getByTestId("login-demo-button"));
    await waitFor(() => expect(calls).toContain("/api/demo/load"));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/overview"));
  });
});
