"use client";

// BE-24 (specs/backend/24_members_whatsapp.md): staff who may view members open a WhatsApp chat with each
// member, with a ready message ({name} becomes the member's name). Nothing is sent by the website: the staff
// member presses Send in WhatsApp. Computers open WhatsApp Web directly (wa.me makes WhatsApp Web write the
// text twice); phones use wa.me, which opens the WhatsApp app.
import { useEffect, useMemo, useState } from "react";
import { toast } from "@/components/toast";
import { api, can, getMe, type Me } from "@/lib/api";

type Row = {
  id: string;
  member_no: string;
  full_name: string;
  email: string;
  phone: string | null;
  category_name: string;
  status: string;
};
type Page = { items: Row[]; page: number; limit: number; total: number };

const DEFAULT_TEXT = "Assalamu Alaikum {name}, ";
const STATUSES = [
  ["active", "Active members"],
  ["", "All members"],
  ["expired", "Expired"],
  ["suspended", "Suspended"],
] as const;

const digits = (phone: string) => phone.replace(/\D/g, "");
const mobile = () =>
  /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent);
const waLink = (phone: string, text: string) =>
  mobile()
    ? `https://wa.me/${digits(phone)}?text=${encodeURIComponent(text)}`
    : `https://web.whatsapp.com/send?phone=${digits(phone)}&text=${encodeURIComponent(text)}`;

export function MembersWhatsApp() {
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const [status, setStatus] = useState<string>("active");
  const [rows, setRows] = useState<Row[] | null>(null);
  const [error, setError] = useState("");
  const [q, setQ] = useState("");
  const [message, setMessage] = useState(DEFAULT_TEXT);
  const [opened, setOpened] = useState<Record<string, boolean>>({});

  useEffect(() => {
    getMe()
      .then(setMe)
      .catch((e) => setError(e.message));
  }, []);

  // every page of the list (100 a page)
  useEffect(() => {
    if (!me || !can(me, "members_view")) return;
    let stop = false;
    (async () => {
      const all: Row[] = [];
      for (let page = 1; page < 100; page++) {
        const r = await api<Page>(
          `/v1/admin/members?limit=100&page=${page}${status ? `&status=${status}` : ""}`,
        );
        all.push(...r.items);
        if (all.length >= r.total || !r.items.length) break;
      }
      if (!stop) setRows(all);
    })().catch(
      (e) =>
        !stop &&
        setError(e instanceof Error ? e.message : "Could not load the members"),
    );
    return () => {
      stop = true;
    };
  }, [me, status]);

  const shown = useMemo(() => {
    const w = q.trim().toLowerCase();
    return (rows || []).filter(
      (r) =>
        !w ||
        [r.full_name, r.member_no, r.phone || "", r.category_name].some((x) =>
          x.toLowerCase().includes(w),
        ),
    );
  }, [rows, q]);
  const withPhone = shown.filter((r) => r.phone);

  if (error) return <div className="card">{error}</div>;
  if (me === undefined) return <div className="card">Loading…</div>;
  if (me === null)
    return (
      <div className="card">
        Please <a href="/staff?next=/admin/members">sign in</a> as DCAB staff.
      </div>
    );
  if (!can(me, "members_view"))
    return (
      <div className="card">
        You do not have access to the member database. A super admin can give
        you the Members (view) permission.
      </div>
    );

  const textFor = (r: Row) => message.replaceAll("{name}", r.full_name);
  const copyNumbers = () =>
    navigator.clipboard
      .writeText(withPhone.map((r) => r.phone).join("\n"))
      .then(() => toast(`${withPhone.length} numbers copied`))
      .catch(() => toast("Could not copy"));

  return (
    <>
      <div className="card">
        <label
          className="mute"
          htmlFor="wa-msg"
          style={{ display: "block", fontSize: 13 }}
        >
          Ready message ({"{name}"} becomes each member&apos;s name; you can
          still change it in WhatsApp before sending)
        </label>
        <textarea
          id="wa-msg"
          className="field"
          rows={3}
          maxLength={1000}
          value={message}
          onChange={(e) => setMessage(e.target.value)}
        />
        <div
          style={{
            display: "flex",
            gap: 8,
            flexWrap: "wrap",
            alignItems: "center",
            marginTop: 8,
          }}
        >
          <select
            className="field"
            style={{ width: "auto", margin: 0 }}
            value={status}
            onChange={(e) => {
              setRows(null);
              setStatus(e.target.value);
            }}
            aria-label="Which members"
          >
            {STATUSES.map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
          <input
            className="field"
            style={{ flex: 1, minWidth: 180, margin: 0 }}
            placeholder="Search name, member no. or number"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            aria-label="Search members"
          />
          <button
            type="button"
            className="btn ghost"
            disabled={!withPhone.length}
            onClick={copyNumbers}
          >
            Copy all numbers
          </button>
        </div>
        {rows && (
          <p className="mute" style={{ fontSize: 13, margin: "8px 0 0" }}>
            {shown.length} members, {withPhone.length} with a mobile number.
            Opened in WhatsApp: {Object.keys(opened).length}.
          </p>
        )}
      </div>
      <div className="card" style={{ marginTop: 16, overflowX: "auto" }}>
        {!rows ? (
          "Loading members…"
        ) : !shown.length ? (
          "No members match."
        ) : (
          <table>
            <thead>
              <tr>
                <th>Member no.</th>
                <th>Name</th>
                <th>Type</th>
                <th>Mobile</th>
                <th>WhatsApp</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((r) => (
                <tr key={r.id}>
                  <td>{r.member_no}</td>
                  <td>{r.full_name}</td>
                  <td>{r.category_name}</td>
                  <td>{r.phone || <span className="mute">none</span>}</td>
                  <td>
                    {r.phone ? (
                      <a
                        className={"chip cwa" + (opened[r.id] ? " done" : "")}
                        href={waLink(r.phone, textFor(r))}
                        target="_blank"
                        rel="noopener noreferrer"
                        onClick={() =>
                          setOpened((o) => ({ ...o, [r.id]: true }))
                        }
                      >
                        {opened[r.id] ? "✓ Opened" : "WhatsApp"}
                      </a>
                    ) : (
                      <span className="mute">no number</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  );
}
