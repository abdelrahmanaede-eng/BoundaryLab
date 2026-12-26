import React from "react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { AppShell, NAV_ITEMS } from "@/components/AppShell";
import { AuthProvider } from "@/components/AuthProvider";
import { ThemeProvider } from "@/components/ThemeProvider";

vi.mock("next/navigation", () => ({ usePathname: () => "/overview", useRouter: () => ({ push: vi.fn(), replace: vi.fn() }) }));

describe("AppShell navigation", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn().mockImplementation((url: string) => {
      if (url === "/api/auth/me") return Promise.resolve({
        ok: true,
        json: async () => ({
          user: { id: "1", email: "admin@northstar.demo", full_name: "Admin", role: "platform_admin", tenant_id: "t1", department: "Platform", permissions: [] },
          tenants: [{ id: "t1", name: "Northstar", slug: "northstar" }], roles: {},
        }),
      });
      return Promise.resolve({ ok: true, json: async () => ({ status: "loaded", test_runs: 3 }) });
    }));
  });

  it("renders all 12 navigation links", async () => {
    render(<ThemeProvider><AuthProvider><AppShell><div>Page content</div></AppShell></AuthProvider></ThemeProvider>);
    await waitFor(() => expect(screen.getByText("Page content")).toBeInTheDocument());
    for (const item of NAV_ITEMS) {
      expect(screen.getByTestId(`nav-${item.href.slice(1)}`)).toBeInTheDocument();
    }
    expect(NAV_ITEMS).toHaveLength(12);
  });

  it("toggles theme and loads demo environment", async () => {
    render(<ThemeProvider><AuthProvider><AppShell><div>Page content</div></AppShell></AuthProvider></ThemeProvider>);
    await waitFor(() => expect(screen.getByTestId("load-demo-button")).toBeInTheDocument());
    fireEvent.click(screen.getByTestId("theme-toggle"));
    expect(document.documentElement.classList.contains("dark")).toBe(false);
    fireEvent.click(screen.getByTestId("load-demo-button"));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Demo loaded"));
  });
});
