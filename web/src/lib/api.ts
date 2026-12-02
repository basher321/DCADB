// Calls to the DCAB API (api.dcaban.org). The session is an HttpOnly cookie set by the API for
// .dcaban.org, so browser requests use credentials: "include" and never see the token.

export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "https://api.dcaban.org").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(public status: number, message: string, public details: unknown = null) {
    super(message);
  }
}

function messageOf(body: unknown, status: number): string {
  // API error shape: {"error": {"code", "message", "details", "request_id"}}
  const e = (body as { error?: { message?: unknown } })?.error;
  if (e && typeof e.message === "string" && e.message) return e.message;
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
  if (!res.ok) throw new ApiError(res.status, messageOf(body, res.status), (body as { error?: { details?: unknown } })?.error?.details ?? null);
  return body as T;
}

export type Me = {
  id: string;
  email: string;
  full_name: string;
  phone: string | null;
  role: "member" | "content_editor" | "finance" | "admin" | "super_admin";
  status: "pending_verification" | "active" | "suspended" | "archived";
  email_verified_at: string | null;
  /** BE-18 permission areas (empty for members; every area for a super admin). */
  permissions?: Permission[];
};

export type Permission =
  | "applications" | "members_view" | "members_edit" | "categories" | "finance" | "finance_reverse"
  | "content" | "events" | "committees" | "messages" | "broadcasts" | "assistant" | "reports"
  | "audit" | "site_settings" | "users";

/** True when this person has at least one of these permission areas (BE-18). */
export function can(me: Me | null | undefined, ...keys: Permission[]): boolean {
  if (!me) return false;
  if (me.role === "super_admin") return true;
  return keys.some((k) => (me.permissions || []).includes(k));
}

/** The signed-in user, or null when signed out. */
export async function getMe(): Promise<Me | null> {
  // /v1/auth/session answers 200 with {"user": null} when signed out (no console error on every page).
  return (await api<{ user: Me | null }>("/v1/auth/session")).user;
}

/** Read one query-string value in the browser (avoids suspending the page on searchParams). */
export function queryParam(name: string): string {
  if (typeof window === "undefined") return "";
  return new URLSearchParams(window.location.search).get(name) || "";
}
