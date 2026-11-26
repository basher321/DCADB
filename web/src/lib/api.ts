// Calls to the DCAB API (api.dcaban.org). The session is an HttpOnly cookie set by the API for
// .dcaban.org, so browser requests use credentials: "include" and never see the token.

export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "https://api.dcaban.org").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

function messageOf(body: unknown, status: number): string {
  const d = (body as { detail?: unknown })?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d) && d[0]?.msg) {
    const field = Array.isArray(d[0].loc) ? d[0].loc[d[0].loc.length - 1] : "";
    return `${field ? field + ": " : ""}${String(d[0].msg).replace(/^Value error, /, "")}`;
  }
  return status >= 500 ? "The server had a problem. Please try again." : "Something went wrong. Please try again.";
}

export async function api<T = unknown>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, headers, ...rest } = init;
  const res = await fetch(`${API_URL}${path}`, {
    credentials: "include",
    ...rest,
    headers: { ...(json !== undefined ? { "Content-Type": "application/json" } : {}), ...headers },
    body: json !== undefined ? JSON.stringify(json) : rest.body,
  });
  const body = res.status === 204 ? null : await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, messageOf(body, res.status));
  return body as T;
}

export type Me = {
  id: string;
  email: string;
  full_name: string;
  role: "member" | "content_editor" | "finance" | "admin" | "super_admin";
  member: { member_no: string; status: string; valid_until: string | null; category_name: string } | null;
};

/** The signed-in user, or null when signed out. */
export async function getMe(): Promise<Me | null> {
  try {
    return await api<Me>("/v1/auth/me");
  } catch (e) {
    if (e instanceof ApiError && e.status === 401) return null;
    throw e;
  }
}

/** Read one query-string value in the browser (avoids suspending the page on searchParams). */
export function queryParam(name: string): string {
  if (typeof window === "undefined") return "";
  return new URLSearchParams(window.location.search).get(name) || "";
}
