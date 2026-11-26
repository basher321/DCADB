"use client";

import { toast, ToastButton } from "@/components/toast";
import { demo, useDemo } from "@/lib/demo-store";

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
const REVENUE = [22, 28, 25, 34, 31, 42, 38, 46];

export function AdminDashboard() {
  const { apps, logs, counts } = useDemo();
  const total = counts.life + counts.pro + counts.gen;
  const decide = (i: number, ok: boolean) => {
    const a = demo.decide(i, ok);
    toast(ok ? `${a.name} approved. Now visible in the member directory` : `${a.name} rejected. Notification sent`);
  };
  const stats: [string, string | number][] = [
    ["Active members", total.toLocaleString("en-US")],
    ["Pending", apps.length],
    ["Revenue this month", "৳4.2L"],
    ["Event sign-ups", "212"],
  ];
  return (
    <>
      <div className="grid g4">
        {stats.map(([l, v]) => (
          <div className="card" key={l}>
            <span className="mute">{l}</span>
            <div className="num">{v}</div>
          </div>
        ))}
      </div>

      <div className="grid g2" style={{ marginTop: 16 }}>
        <div className="card">
          <h3>Pending applications</h3>
          <table>
            <tbody>
              {apps.length ? (
                apps.map((a, i) => (
                  <tr key={a.name + i}>
                    <td>
                      <b>{a.name}</b>
                      <div className="mute" style={{ fontSize: 13 }}>
                        {a.plan} · {a.docs} · {a.payment}
                        {a.profession ? ` · ${a.profession}, ${a.city}` : ""}
                      </div>
                    </td>
                    <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                      <button type="button" className="mini ok" onClick={() => decide(i, true)}>
                        Approve
                      </button>{" "}
                      <button type="button" className="mini no" onClick={() => decide(i, false)}>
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
          <h3>Monthly revenue (৳ thousand)</h3>
          <svg viewBox="0 0 300 150" width="100%" role="img" aria-label="Revenue by month">
            {REVENUE.map((v, i) => (
              <g key={i}>
                <rect x={i * 36 + 8} y={140 - v * 2.7} width="24" height={v * 2.7} rx="7" fill={i === 7 ? "var(--g)" : "var(--s2)"} />
                <text x={i * 36 + 20} y={134 - v * 2.7} textAnchor="middle" fontSize="9" fill="var(--mute)">
                  {v}
                </text>
              </g>
            ))}
          </svg>
        </div>
      </div>

      <div className="sec" style={{ marginTop: 40 }}>
        <h2>Modules</h2>
        <div className="grid g4">
          {MODS.map(([m, items]) => (
            <div className="card sm" key={m}>
              <b>{m}</b>
              <div className="chips">
                {items.map((c) =>
                  c === "Integrations" ? (
                    <a key={c} href="/admin/settings" className="chip">
                      {c}
                    </a>
                  ) : (
                    <ToastButton key={c} msg={`${c} opened`} className="chip">
                      {c}
                    </ToastButton>
                  ),
                )}
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="card" style={{ marginTop: 16 }}>
        <h3>Audit log</h3>
        {logs.map((l, i) => (
          <div key={i} className="mute" style={{ padding: "7px 0", borderBottom: "1px solid var(--line)", fontSize: 14 }}>
            {l}
          </div>
        ))}
      </div>
    </>
  );
}
