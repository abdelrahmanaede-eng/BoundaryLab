export type SessionUser = {
  id: string;
  email: string;
  full_name: string;
  role: string;
  tenant_id: string;
  department: string;
  permissions: string[];
};

export type AuthState = {
  user: SessionUser;
  tenants: { id: string; name: string; slug: string }[];
  roles: Record<string, string[]>;
};

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

let csrfToken = "";
export function setCsrf(token: string) {
  csrfToken = token;
}

export async function api<T = unknown>(
  path: string,
  options: { method?: string; body?: unknown; raw?: boolean } = {},
): Promise<T> {
  const method = options.method || "GET";
  const headers: Record<string, string> = {};
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    headers["X-CSRF-Token"] = csrfToken || document.cookie.match(/bl_csrf=([^;]+)/)?.[1] || "";
  }
  const res = await fetch(path, {
    method,
    headers,
    credentials: "include",
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
  });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (typeof data.detail === "string") detail = data.detail;
    } catch {
      // ignore non-JSON error body
    }
    throw new ApiError(detail, res.status);
  }
  if (options.raw) return (await res.text()) as T;
  return (await res.json()) as T;
}

export function downloadText(filename: string, content: string, mime: string) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
