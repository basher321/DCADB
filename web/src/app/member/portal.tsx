"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { PayButton, payInvoice } from "@/components/actions";
import { IdCard } from "@/components/id-card";
import { toast } from "@/components/toast";
import { API_URL, ApiError, api, getMe, type Me } from "@/lib/api";

const TABS = ["Overview", "My profile", "Membership", "Digital ID", "Finance", "Events", "Certificates", "Notifications"];
const DHAKA = { timeZone: "Asia/Dhaka" } as const;
const d = (iso?: string | null) => (iso ? new Date(iso).toLocaleDateString("en-GB", { ...DHAKA, day: "2-digit", month: "short", year: "numeric" }) : "");
const taka = (p: number) => `৳${Math.floor(p / 100).toLocaleString("en-US")}${p % 100 ? `.${String(p % 100).padStart(2, "0")}` : ""}`;

type Overview = {
  member_no: string; full_name: string; category: string; status: string; joined_on: string; valid_until: string | null;
  days_left: number | null; unread_notifications: number; open_invoices: number;
  next_event: { slug: string; title: string; starts_at: string; ticket_code: string } | null;
};

/** Load once; errors become a message. */
function useLoad<T>(path: string) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const reload = useCallback(() => {
    api<T>(path)
      .then(setData)
      .catch((e) => setError(e.message));
  }, [path]);
  useEffect(reload, [reload]);
  return { data, error, reload };
}

const Loading = ({ error }: { error?: string }) => <div className="card">{error ? <span className="err">{error}</span> : "Loading…"}</div>;

const Cards = ({ items }: { items: React.ReactNode[] }) => (
  <div className="grid g3">
    {items.map((x, i) => (
      <div className="card" key={i}>
        {x}
      </div>
    ))}
  </div>
);

function OverviewPanel({ o }: { o: Overview }) {
  const C = 276;
  const left = Math.max(0, o.days_left ?? 365);
  return (
    <>
      <h2>Welcome back, {o.full_name.split(" ")[0]}</h2>
      <p className="mute" style={{ marginBottom: 16 }}>
        {o.category} member {o.member_no} · {o.status === "active" ? "your membership is active" : `status: ${o.status}`}.
      </p>
      <Cards
        items={[
          <div key="d" style={{ display: "flex", gap: 16, alignItems: "center" }}>
            <svg width="104" height="104" viewBox="0 0 110 110" aria-hidden="true">
              <circle cx="55" cy="55" r="44" fill="none" stroke="var(--s2)" strokeWidth="10" />
              <circle cx="55" cy="55" r="44" fill="none" stroke="var(--g)" strokeWidth="10" strokeLinecap="round" strokeDasharray={`${(C * Math.min(left, 365)) / 365} ${C}`} transform="rotate(-90 55 55)" />
            </svg>
            <div>
              <div className="num">{o.days_left === null ? "∞" : left}</div>
              <span className="mute">{o.days_left === null ? "life membership" : "days left"}</span>
            </div>
          </div>,
          <>
            <span className="mute">Next event</span>
            {o.next_event ? (
              <>
                <h3 style={{ marginTop: 6 }}>{o.next_event.title}</h3>
                <span className="mute">
                  {d(o.next_event.starts_at)} · ticket {o.next_event.ticket_code}
                </span>
              </>
            ) : (
              <p style={{ marginTop: 6 }}>
                <Link href="/events">See upcoming events</Link>
              </p>
            )}
          </>,
          <>
            <span className="mute">Unread notifications</span>
            <div className="num">{o.unread_notifications}</div>
            {o.open_invoices > 0 && <span className="tag w">{o.open_invoices} invoice(s) to pay</span>}
          </>,
        ]}
      />
    </>
  );
}

function ProfilePanel() {
  const [f, setF] = useState({ profession: "", organization: "", designation: "", city: "", bio: "" });
  const [show, setShow] = useState<"" | "yes" | "no">("");
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value });
  return (
    <>
      <h2>My profile</h2>
      <p className="mute">Fill in only what you want to change.</p>
      <div className="card" style={{ marginTop: 14 }}>
        <input className="field" placeholder="Profession" aria-label="Profession" value={f.profession} onChange={set("profession")} />
        <input className="field" placeholder="Organization" aria-label="Organization" value={f.organization} onChange={set("organization")} />
        <input className="field" placeholder="Designation" aria-label="Designation" value={f.designation} onChange={set("designation")} />
        <input className="field" placeholder="City" aria-label="City" value={f.city} onChange={set("city")} />
        <textarea className="field" rows={3} placeholder="Short bio" aria-label="Bio" value={f.bio} onChange={set("bio")} />
        <select className="field" aria-label="Directory listing" value={show} onChange={(e) => setShow(e.target.value as "" | "yes" | "no")}>
          <option value="">Directory listing: no change</option>
          <option value="yes">Show me in the member directory</option>
          <option value="no">Hide me from the member directory</option>
        </select>
        <button
          type="button"
          className="btn g"
          style={{ marginTop: 8 }}
          disabled={busy}
          onClick={async () => {
            const body: Record<string, unknown> = Object.fromEntries(Object.entries(f).filter(([, v]) => v.trim()));
            if (show) body.show_in_directory = show === "yes";
            if (!Object.keys(body).length) return toast("Nothing to change");
            setBusy(true);
            try {
              await api("/v1/me/member", { method: "PATCH", json: body });
              toast("Profile saved");
              setF({ profession: "", organization: "", designation: "", city: "", bio: "" });
              setShow("");
            } catch (e) {
              toast(e instanceof Error ? e.message : "Could not save");
            } finally {
              setBusy(false);
            }
          }}
        >
          Save changes
        </button>
      </div>
    </>
  );
}

type Membership = {
  category: string; status: string; valid_until: string | null;
  renewal: { allowed: boolean; reason: string | null; fee_poisha: number | null; next_period_end: string | null; open_invoice: { id: string } | null };
  upgrade: { open_request: { to_category: string; status: string; invoice: { id: string; status: string } | null } | null; options: { code: string; name: string; fee_display: string }[] };
};

function MembershipPanel() {
  const { data: m, error, reload } = useLoad<Membership>("/v1/me/membership");
  const [to, setTo] = useState("");
  if (!m) return <Loading error={error} />;
  const r = m.renewal;
  return (
    <>
      <h2>Membership</h2>
      <Cards
        items={[
          <>
            <span className="tag">{m.status}</span>
            <h3 style={{ margin: "10px 0 2px" }}>{m.category}</h3>
            <p className="mute">{m.valid_until ? `Valid until ${d(m.valid_until)}` : "No expiry"}</p>
          </>,
          <>
            <b>Renew</b>
            {r.open_invoice ? (
              <>
                <p className="mute" style={{ margin: "6px 0 12px" }}>Your renewal invoice is waiting for payment.</p>
                <PayButton invoiceId={r.open_invoice.id} label="Pay renewal" className="btn g" />
              </>
            ) : r.allowed ? (
              <>
                <p className="mute" style={{ margin: "6px 0 12px" }}>
                  {r.fee_poisha != null ? `${taka(r.fee_poisha)}` : ""} {r.next_period_end ? `until ${d(r.next_period_end)}` : ""}
                </p>
                <button
                  type="button"
                  className="btn g"
                  onClick={() =>
                    api<{ invoice: { id: string } }>("/v1/me/membership/renew", { method: "POST" })
                      .then((x) => payInvoice(x.invoice.id))
                      .catch((e) => toast(e.message))
                  }
                >
                  Renew membership
                </button>
              </>
            ) : (
              <p className="mute" style={{ marginTop: 6 }}>{r.reason || "Renewal is not open yet."}</p>
            )}
          </>,
          <>
            <b>Move up</b>
            {m.upgrade.open_request ? (
              <p className="mute" style={{ marginTop: 6 }}>
                Request to become {m.upgrade.open_request.to_category}: {m.upgrade.open_request.status}.
                {m.upgrade.open_request.invoice?.status === "open" && (
                  <>
                    <br />
                    <PayButton invoiceId={m.upgrade.open_request.invoice.id} label="Pay upgrade" />
                  </>
                )}
              </p>
            ) : m.upgrade.options.length ? (
              <>
                <select className="field" value={to} onChange={(e) => setTo(e.target.value)} aria-label="Upgrade to">
                  <option value="">Choose a category</option>
                  {m.upgrade.options.map((o) => (
                    <option key={o.code} value={o.code}>
                      {o.name} · {o.fee_display}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  className="btn ghost"
                  disabled={!to}
                  onClick={() =>
                    api("/v1/me/membership/upgrade", { method: "POST", json: { to_category_code: to } })
                      .then(() => {
                        toast("Upgrade request sent");
                        reload();
                      })
                      .catch((e) => toast(e.message))
                  }
                >
                  Request upgrade
                </button>
              </>
            ) : (
              <p className="mute" style={{ marginTop: 6 }}>No upgrade available.</p>
            )}
          </>,
        ]}
      />
    </>
  );
}

type DigitalId = { member_no: string; full_name: string; category_name: string; status: string; valid_until: string | null; verify_url: string; qr_svg: string };

function DigitalIdPanel() {
  const { data: id, error } = useLoad<DigitalId>("/v1/me/digital-id");
  if (!id) return <Loading error={error} />;
  return (
    <>
      <h2>Digital ID</h2>
      <div className="grid g2" style={{ marginTop: 14 }}>
        <IdCard big name={id.full_name} memberNo={id.member_no} category={id.category_name} status={id.valid_until ? `Valid until ${d(id.valid_until)}` : id.status} qrSvg={id.qr_svg} />
        <div className="card">
          <p className="mute">Anyone can scan this code to confirm that your membership is valid. Public verification needs no login.</p>
          <a className="btn g" style={{ margin: "14px 8px 0 0" }} href={`${API_URL}/v1/me/digital-id/qr.png`} target="_blank" rel="noopener">
            Download QR
          </a>
          <button
            type="button"
            className="btn ghost"
            style={{ marginTop: 14 }}
            onClick={() => navigator.clipboard.writeText(id.verify_url).then(() => toast("Verification link copied"))}
          >
            Copy verification link
          </button>
        </div>
      </div>
    </>
  );
}

type Invoice = { id: string; invoice_no: string; description: string; amount_display: string; status: string; refunded: boolean; created_at: string; receipt_no: string | null };

function FinancePanel() {
  const { data, error } = useLoad<Invoice[]>("/v1/me/invoices");
  if (!data) return <Loading error={error} />;
  return (
    <>
      <h2>Finance</h2>
      <div className="card" style={{ marginTop: 14 }}>
        {data.length ? (
          <table>
            <thead>
              <tr>
                <th>Item</th>
                <th>Date</th>
                <th>Amount</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {data.map((p) => (
                <tr key={p.id}>
                  <td>
                    {p.description}
                    <div className="mute" style={{ fontSize: 12 }}>
                      {p.invoice_no} · {p.refunded ? "refunded" : p.status}
                    </div>
                  </td>
                  <td>{d(p.created_at)}</td>
                  <td>{p.amount_display}</td>
                  <td>
                    {p.status === "open" ? (
                      <PayButton invoiceId={p.id} />
                    ) : p.receipt_no ? (
                      <a className="mini" href={`${API_URL}/v1/me/receipts/${p.receipt_no}.pdf`} target="_blank" rel="noopener">
                        Receipt
                      </a>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p className="mute">No invoices yet.</p>
        )}
      </div>
    </>
  );
}

type MyReg = { id: string; status: string; ticket_code: string; online_url: string | null; event: { title: string; starts_at: string; city: string | null; mode: string }; invoice: { id: string; status: string } | null };

function EventsPanel() {
  const { data, error, reload } = useLoad<MyReg[]>("/v1/me/events");
  if (!data) return <Loading error={error} />;
  return (
    <>
      <h2>Events</h2>
      <div className="card" style={{ marginTop: 14 }}>
        {data.length ? (
          data.map((r) => (
            <div key={r.id} className="row" style={{ padding: "12px 0", borderBottom: "1px solid var(--line)", gap: 12 }}>
              <div>
                <b>{r.event.title}</b>
                <div className="mute" style={{ fontSize: 13 }}>
                  {d(r.event.starts_at)} · {r.event.mode === "online" ? "Online" : r.event.city} · {r.status} · ticket {r.ticket_code}
                </div>
                {r.online_url && (
                  <a href={r.online_url} target="_blank" rel="noopener">
                    Join online
                  </a>
                )}
              </div>
              <div style={{ whiteSpace: "nowrap" }}>
                {r.invoice?.status === "open" && <PayButton invoiceId={r.invoice.id} />}{" "}
                {["confirmed", "pending_payment", "waitlisted"].includes(r.status) && (
                  <button
                    type="button"
                    className="mini no"
                    onClick={() =>
                      api(`/v1/me/events/registrations/${r.id}/cancel`, { method: "POST" })
                        .then(() => {
                          toast("Registration cancelled");
                          reload();
                        })
                        .catch((e) => toast(e.message))
                    }
                  >
                    Cancel
                  </button>
                )}
              </div>
            </div>
          ))
        ) : (
          <p className="mute">
            No registrations yet. <Link href="/events">See upcoming events</Link>
          </p>
        )}
      </div>
    </>
  );
}

type Cert = { id: string; certificate_no: string; title: string; issued_on: string; status: string; pdf_url: string };

function CertificatesPanel() {
  const { data, error, reload } = useLoad<Cert[]>("/v1/me/certificates");
  if (!data) return <Loading error={error} />;
  return (
    <>
      <h2>Certificates</h2>
      <div className="card" style={{ marginTop: 14 }}>
        {data.map((c) => (
          <div key={c.id} style={{ padding: "10px 0", borderBottom: "1px solid var(--line)" }}>
            <b>{c.title}</b> {c.status === "revoked" && <span className="tag w">revoked</span>}
            <p className="mute" style={{ margin: "4px 0 8px" }}>
              {c.certificate_no} · issued {d(c.issued_on)}
            </p>
            <a className="mini" href={c.pdf_url.startsWith("/") ? `${API_URL}${c.pdf_url}` : c.pdf_url} target="_blank" rel="noopener">
              Download PDF
            </a>
          </div>
        ))}
        {!data.length && <p className="mute">No certificates yet.</p>}
        <button
          type="button"
          className="btn ghost"
          style={{ marginTop: 12 }}
          onClick={() =>
            api("/v1/me/certificates/membership", { method: "POST" })
              .then(() => {
                toast("Membership certificate ready");
                reload();
              })
              .catch((e) => toast(e.message))
          }
        >
          Get my membership certificate
        </button>
      </div>
    </>
  );
}

type Note = { id: string; title: string; body: string | null; link_url: string | null; read_at: string | null; created_at: string };

function NotificationsPanel() {
  const { data, error, reload } = useLoad<{ items: Note[] }>("/v1/me/notifications?limit=50");
  if (!data) return <Loading error={error} />;
  return (
    <>
      <h2>Notifications</h2>
      <div className="card" style={{ marginTop: 14 }}>
        {data.items.length ? (
          <>
            {data.items.map((n) => (
              <div key={n.id} style={{ padding: "12px 0", borderBottom: "1px solid var(--line)", fontWeight: n.read_at ? 400 : 600 }}>
                {n.title}
                <div className="mute" style={{ fontSize: 13, fontWeight: 400 }}>
                  {d(n.created_at)} {n.body ? `· ${n.body}` : ""}
                </div>
              </div>
            ))}
            <button
              type="button"
              className="mini"
              style={{ marginTop: 10 }}
              onClick={() => api("/v1/me/notifications/read-all", { method: "POST" }).then(reload)}
            >
              Mark all as read
            </button>
          </>
        ) : (
          <p className="mute">No notifications.</p>
        )}
      </div>
    </>
  );
}

type Application = { application_no: string; status: string; category_name: string; correction_note: string | null; decision_note: string | null };

/** Signed in but not (yet) a member: show the application, or point to Apply. */
function NotMember() {
  const [app, setApp] = useState<Application | null | undefined>(undefined);
  useEffect(() => {
    api<Application>("/v1/applications/mine")
      .then(setApp)
      .catch(() => setApp(null));
  }, []);
  if (app === undefined) return <Loading />;
  return (
    <div className="card">
      {app ? (
        <>
          <h2>Your application {app.application_no}</h2>
          <p style={{ marginTop: 8 }}>
            {app.category_name} · <span className="tag w">{app.status.replace(/_/g, " ")}</span>
          </p>
          {(app.correction_note || app.decision_note) && <p className="mute">{app.correction_note || app.decision_note}</p>}
          <Link className="btn g" href="/apply" style={{ marginTop: 12 }}>
            Open application
          </Link>
        </>
      ) : (
        <>
          <h2>You are not a member yet</h2>
          <p className="mute">Apply online; your member portal opens as soon as your application is approved.</p>
          <Link className="btn g" href="/apply" style={{ marginTop: 12 }}>
            Apply for membership
          </Link>
        </>
      )}
    </div>
  );
}

export function MemberPortal() {
  const [tab, setTab] = useState(0);
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const [o, setO] = useState<Overview | null | undefined>(undefined);
  useEffect(() => {
    getMe()
      .then(async (m) => {
        setMe(m);
        if (!m) return;
        try {
          setO(await api<Overview>("/v1/me/member"));
        } catch (e) {
          setO(e instanceof ApiError && e.status === 404 ? null : null);
        }
      })
      .catch(() => setMe(null));
  }, []);

  if (me === undefined || (me && o === undefined)) return <Loading />;
  if (!me)
    return (
      <div className="card">
        <h2>Member portal</h2>
        <p className="mute">Please sign in to see your digital ID, payments and certificates.</p>
        <Link className="btn g" href="/login?next=/member" style={{ marginTop: 12 }}>
          Sign in
        </Link>{" "}
        <Link className="btn ghost" href="/apply" style={{ marginTop: 12 }}>
          Apply for membership
        </Link>
      </div>
    );
  if (!o) return <NotMember />;
  const panels = [
    () => <OverviewPanel o={o} />,
    ProfilePanel,
    MembershipPanel,
    DigitalIdPanel,
    FinancePanel,
    EventsPanel,
    CertificatesPanel,
    NotificationsPanel,
  ];
  const Panel = panels[tab];
  return (
    <div className="layout">
      <div className="side">
        {TABS.map((t, i) => (
          <a
            key={t}
            href="#"
            className={i === tab ? "cur" : ""}
            onClick={(e) => {
              e.preventDefault();
              setTab(i);
            }}
          >
            {t}
          </a>
        ))}
      </div>
      <div>
        <Panel />
      </div>
    </div>
  );
}
