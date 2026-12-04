"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { toast } from "@/components/toast";
import { api, can, getMe, type Me } from "@/lib/api";

type Category = { code: string; name: string };

const DIVISIONS = ["dhaka", "chattogram", "rajshahi", "khulna", "barishal", "sylhet", "rangpur", "mymensingh"];
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

export function BulkEmailForm() {
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const [cats, setCats] = useState<Category[]>([]);
  const [audience, setAudience] = useState("active_members");
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [link, setLink] = useState("");
  const [count, setCount] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    getMe()
      .catch(() => null)
      .then((m) => {
        setMe(m);
        if (m && can(m, "broadcasts")) api<Category[]>("/v1/membership/categories").then(setCats).catch(() => setCats([]));
      });
  }, []);

  // A changed audience needs a new count before sending.
  const pick = (a: string) => {
    setAudience(a);
    setCount(null);
  };

  const preview = async () => {
    setBusy(true);
    try {
      const r = await api<{ count: number }>("/v1/admin/broadcasts/preview", { method: "POST", json: { audience } });
      setCount(r.count);
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not count the members");
    } finally {
      setBusy(false);
    }
  };

  const send = async (e: React.FormEvent) => {
    e.preventDefault();
    if (count === null) return toast("Count the members first");
    if (!count) return toast("No members in this group");
    if (!window.confirm(`Send this email to ${count} member${count === 1 ? "" : "s"}?`)) return;
    setBusy(true);
    try {
      const r = await api<{ count: number }>("/v1/admin/broadcasts", {
        method: "POST",
        json: { audience, title: title.trim(), body: body.trim() || null, link_url: link.trim() || null, also_email: true, confirm_count: count },
      });
      toast(`Email queued for ${r.count} member${r.count === 1 ? "" : "s"}`);
      setTitle("");
      setBody("");
      setLink("");
      setCount(null);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not send the email");
      setCount(null);
    } finally {
      setBusy(false);
    }
  };

  if (me === undefined) return <div className="card">Loading…</div>;
  if (!me || !can(me, "broadcasts"))
    return (
      <div className="card">
        {me ? "Only an admin or a super admin can send bulk email." : "Please sign in with a staff account."}{" "}
        {!me && <Link href="/staff?next=/admin/bulk-email">Sign in</Link>}
      </div>
    );

  return (
    <form className="card" onSubmit={send}>
      <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
        <h3>Write the email</h3>
        <a className="btn ghost" href="https://webmail.dcaban.org" target="_blank" rel="noopener" style={{ marginLeft: "auto" }}>
          Open webmail
        </a>
      </div>
      <label>
        Send to
        <select className="field" value={audience} onChange={(e) => pick(e.target.value)}>
          <option value="active_members">All active members</option>
          <option value="all_members">All members (also expired and suspended)</option>
          {cats.map((c) => (
            <option key={c.code} value={`category:${c.code}`}>
              Active members: {c.name}
            </option>
          ))}
          {DIVISIONS.map((d) => (
            <option key={d} value={`division:${d}`}>
              Active members in {cap(d)} division
            </option>
          ))}
        </select>
      </label>
      <label>
        Subject
        <input className="field" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} required />
      </label>
      <label>
        Message
        <textarea className="field" rows={8} value={body} onChange={(e) => setBody(e.target.value)} maxLength={2000} />
      </label>
      <label>
        Link (optional, shown in the member portal notice)
        <input className="field" value={link} onChange={(e) => setLink(e.target.value)} maxLength={500} placeholder="https://… or /member" pattern="^(https://|/).*" />
      </label>
      <p className="mute" style={{ fontSize: 14 }}>
        Each member also sees this message in their member portal. One bulk email can be sent every 10 minutes. Members who turned off optional emails do not get it.
      </p>
      <p style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
        <button type="button" className="btn ghost" onClick={preview} disabled={busy}>
          Count members
        </button>
        <button className="btn" disabled={busy || count === null || !title.trim()}>
          {busy ? "Working…" : count === null ? "Send bulk email" : `Send to ${count} member${count === 1 ? "" : "s"}`}
        </button>
        {count !== null && <span className="mute">{count} member{count === 1 ? "" : "s"} in this group</span>}
      </p>
    </form>
  );
}
