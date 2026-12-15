"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { toast, ToastButton } from "@/components/toast";
import { API_URL, api, can, getMe, type Me } from "@/lib/api";

const MODS: [string, string[]][] = [
  ["Membership management", ["Applications", "Member database", "Categories", "Renewals and verification"]],
  ["Committee management", ["Executive committee", "Sub committees", "Divisional committees"]],
  ["Finance management", ["Payments", "Invoices", "Financial reports"]],
  ["Event management", ["Create events", "Registrations", "Attendance"]],
  ["Website CMS", ["Pages", "News", "Notices", "Gallery"]],
  ["User and staff management", ["Admin roles", "Staff permissions", "Audit logs"]],
  ["Reports and analytics", ["Growth", "Revenue", "Engagement"]],
  ["System settings", ["Branding", "Integrations", "Security"]],
];

type Dash = {
  members?: { active_members: number; pending_applications: { total: number }; expiring_in_30_days: number };
  money?: { revenue_this_month: { net_display: string }; last_months: { month: string; net_poisha: number }[]; payments_pending_verification: number };
  events?: { signups_this_month: number };
  activity?: { items: { id: string; occurred_at: string; summary: string; actor: { full_name: string } | null }[] };
  inbox?: { new_messages: number };
};
type Row = { id: string; application_no: string; full_name: string; category_name: string; status: string; documents: string; payment: string };

const DHAKA = { timeZone: "Asia/Dhaka" } as const;
const ago = (iso: string) => new Date(iso).toLocaleString("en-GB", { ...DHAKA, day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });

function lastYear() {
  const to = new Date();
  const from = new Date(to);
  from.setFullYear(to.getFullYear() - 1);
  const f = (x: Date) => x.toISOString().slice(0, 10);
  return `from=${f(from)}&to=${f(to)}`;
}

/** Chips that lead somewhere real; the rest keep the reference's placeholder behaviour. BE-18: by permission. */
function chipHref(c: string, me: Me): string | null {
  const range = lastYear();
  const map: Record<string, string> = {};
  if (can(me, "applications")) map.Applications = "#applications";
  if (can(me, "audit")) map["Audit logs"] = "#audit";
  if (can(me, "reports")) map.Growth = `${API_URL}/v1/admin/reports/membership-growth.csv?${range}`;
  if (can(me, "finance", "reports")) {
    map.Revenue = `${API_URL}/v1/admin/reports/revenue.csv?${range}`;
    map["Financial reports"] = `${API_URL}/v1/admin/reports/revenue.csv?${range}`;
  }
  if (can(me, "events", "reports")) map.Engagement = `${API_URL}/v1/admin/reports/engagement.csv?${range}`;
  if (can(me, "events")) {
    map["Create events"] = "/admin/content?tab=events";
    map.Registrations = "/admin/content?tab=events";
    map.Attendance = "/admin/content?tab=events";
  }
  if (can(me, "content")) {
    map.News = "/admin/content?tab=news";
    map.Notices = "/admin/content?tab=news";
    map.Gallery = "/admin/content?tab=gallery";
  }
  if (can(me, "categories")) map.Categories = "/admin/content?tab=types";
  if (can(me, "members_view")) map["Member database"] = "/admin/members"; // BE-24: WhatsApp each member
  if (can(me, "committees")) {
    map["Executive committee"] = "/admin/committees";
    map["Sub committees"] = "/admin/committees";
    map["Divisional committees"] = "/admin/committees";
  }
  if (can(me, "users")) {
    map["Admin roles"] = "/admin/users";
    map["Staff permissions"] = "/admin/users";
  }
  if (can(me, "site_settings")) map.Branding = "/admin/settings";
  if (me.role === "super_admin") map.Integrations = "/admin/settings";
  return map[c] || null;
}

export function AdminDashboard() {
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const [dash, setDash] = useState<Dash | null>(null);
  const [apps, setApps] = useState<Row[] | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    const m = await getMe().catch(() => null);
    setMe(m);
    if (!m || m.role === "member") return;
    try {
      setDash(await api<Dash>("/v1/admin/dashboard"));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load the dashboard");
    }
    if (can(m, "applications")) {
      const r = await api<{ items: Row[] }>("/v1/admin/applications?status=under_review&status=payment_pending&limit=20").catch(() => ({ items: [] }));
      setApps(r.items);
    }
  }, []);
  useEffect(() => {
    // load() awaits the API before it sets any state
    // eslint-disable-next-line react-hooks/set-state-in-effect
    load();
  }, [load]);

  const decide = async (a: Row, ok: boolean, waive = false) => {
    try {
      if (waive && !window.confirm(`Approve ${a.full_name} without payment? The unpaid fee is cancelled.`)) return;
      if (ok) {
        await api(`/v1/admin/applications/${a.id}/approve`, { method: "POST", json: { note: null, waive_fee: waive } });
        toast(`${a.full_name} approved${waive ? " without payment" : ""}. Now visible in the member directory`);
      } else {
        const note = window.prompt(`Reason for rejecting ${a.full_name} (sent to the applicant):`);
        if (!note || note.trim().length < 5) return toast("Rejection needs a reason of at least 5 characters");
        await api(`/v1/admin/applications/${a.id}/reject`, { method: "POST", json: { note: note.trim() } });
        toast(`${a.full_name} rejected. Notification sent`);
      }
      load();
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not save the decision");
    }
  };

  if (me === undefined) return <div className="card">Loading…</div>;
  if (!me || me.role === "member")
    return (
      <div className="card">
        {me ? "This page is for DCAB staff." : "Please sign in with a staff account."}{" "}
        {!me && <Link href="/staff?next=/admin">Sign in</Link>}
      </div>
    );

  const months = dash?.money?.last_months || [];
  const max = Math.max(1, ...months.map((x) => Math.abs(x.net_poisha)));
  const stats: [string, string | number][] = [
    ["Active members", dash?.members ? dash.members.active_members.toLocaleString("en-US") : "—"],
    ["Pending", dash?.members ? dash.members.pending_applications.total.toLocaleString("en-US") : "—"],
    ["Revenue this month", dash?.money ? dash.money.revenue_this_month.net_display : "—"],
    ["Event sign-ups", dash?.events ? dash.events.signups_this_month.toLocaleString("en-US") : "—"],
  ];

  return (
    <>
      {error && <p className="err">{error}</p>}
      {(me.role === "super_admin" || can(me, "categories", "events", "content", "users", "broadcasts", "site_settings")) && (
        <p style={{ marginBottom: 12, display: "flex", flexWrap: "wrap", gap: 8 }}>
          {can(me, "site_settings") && (
            <Link className="btn ghost" href="/admin/settings">
              {me.role === "super_admin" ? "Settings: website, signature, payments, mail and AI assistant" : "Settings: brand, home page, contact and social links"}
            </Link>
          )}
          {can(me, "categories", "events", "content") && (
            <Link className="btn ghost" href="/admin/content">
              Website content: membership types, events, news, publications, gallery, partners
            </Link>
          )}
          {can(me, "users") && (
            <Link className="btn ghost" href="/admin/users">
              Users and staff: invite staff, choose roles and permissions
            </Link>
          )}
          {can(me, "broadcasts") && (
            <Link className="btn ghost" href="/admin/bulk-email">
              Bulk email: send one email to many members
            </Link>
          )}
        </p>
      )}
      <div className="grid g4">
        {stats.map(([l, v]) => (
          <div className="card" key={l}>
            <span className="mute">{l}</span>
            <div className="num">{v}</div>
          </div>
        ))}
      </div>

      <div className="grid g2" style={{ marginTop: 16 }}>
        <div className="card" id="applications">
          <h3>Pending applications</h3>
          <table>
            <tbody>
              {apps === null ? (
                <tr>
                  <td className="mute">Reviewing applications is not part of your permissions.</td>
                </tr>
              ) : apps.length ? (
                apps.map((a) => (
                  <tr key={a.id}>
                    <td>
                      <b>{a.full_name}</b>
                      <div className="mute" style={{ fontSize: 13 }}>
                        {a.application_no} · {a.category_name} · {a.documents} · {a.payment}
                      </div>
                    </td>
                    <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                      {a.status === "payment_pending" ? (
                        <button type="button" className="mini ok" onClick={() => decide(a, true, true)}>
                          Approve without payment
                        </button>
                      ) : (
                        <button type="button" className="mini ok" onClick={() => decide(a, true)}>
                          Approve
                        </button>
                      )}{" "}
                      <button type="button" className="mini no" onClick={() => decide(a, false)}>
                        Reject
                      </button>
                    </td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td className="mute">All applications reviewed. New ones will appear here.</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
        <div className="card">
          <h3>Monthly revenue (net)</h3>
          {months.length ? (
            <svg viewBox="0 0 300 150" width="100%" role="img" aria-label="Revenue by month">
              {months.map((x, i) => {
                const h = (Math.abs(x.net_poisha) / max) * 110;
                return (
                  <g key={x.month}>
                    <rect x={i * 36 + 8} y={140 - h} width="24" height={Math.max(h, 1)} rx="7" fill={i === months.length - 1 ? "var(--g)" : "var(--s2)"} />
                    <text x={i * 36 + 20} y={150} textAnchor="middle" fontSize="8" fill="var(--mute)">
                      {x.month.slice(5)}
                    </text>
                    <text x={i * 36 + 20} y={134 - h} textAnchor="middle" fontSize="8" fill="var(--mute)">
                      {Math.round(x.net_poisha / 100000)}k
                    </text>
                  </g>
                );
              })}
            </svg>
          ) : (
            <p className="mute">Shown to admins and finance.</p>
          )}
        </div>
      </div>

      <div className="sec" style={{ marginTop: 40 }}>
        <h2>Modules</h2>
        <div className="grid g4">
          {MODS.map(([m, items]) => (
            <div className="card sm" key={m}>
              <b>{m}</b>
              <div className="chips">
                {items.map((c) => {
                  const href = chipHref(c, me);
                  return href ? (
                    <a key={c} href={href} className="chip" target={href.startsWith("http") ? "_blank" : undefined} rel="noopener">
                      {c}
                    </a>
                  ) : (
                    <ToastButton key={c} msg={`${c}: managed by DCAB staff through the admin API`} className="chip">
                      {c}
                    </ToastButton>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="card" style={{ marginTop: 16 }} id="audit">
        <h3>Audit log</h3>
        {dash?.activity?.items.length ? (
          dash.activity.items.map((l) => (
            <div key={l.id} className="mute" style={{ padding: "7px 0", borderBottom: "1px solid var(--line)", fontSize: 14 }}>
              {l.summary} · {l.actor?.full_name || "system"} · {ago(l.occurred_at)}
            </div>
          ))
        ) : (
          <p className="mute">Recent changes appear here for admins.</p>
        )}
      </div>
    </>
  );
}
