"use client";

import { useState } from "react";
import { toast } from "@/components/toast";
import { API_URL, api } from "@/lib/api";
import { F, FilePick, Mini, Row, StatusTag, fail, fromLocal, full, showDate, toLocal, toPoisha, toTaka, useList } from "./kit";

type Ev = {
  id: string; title: string; summary: string | null; description: string | null; kind: string; audience: string; mode: string;
  venue_name: string | null; venue_address: string | null; city: string | null; division: string | null; online_url: string | null;
  starts_at: string; ends_at: string; registration_opens_at: string | null; registration_closes_at: string | null;
  capacity: number | null; fee_member_poisha: number; fee_public_poisha: number | null; is_featured: boolean; status: string;
  cover_url: string | null; registrations: number; fee_display: string;
};
type Reg = { id: string; name: string | null; email: string | null; phone: string | null; status: string; ticket_code: string; checked_in_at: string | null };

const KINDS: [string, string][] = [["conference", "Conference"], ["seminar", "Seminar"], ["workshop", "Workshop"], ["webinar", "Webinar"], ["networking", "Networking"], ["meeting", "Meeting"], ["agm", "AGM"], ["other", "Other"]];
const DIVISIONS = ["", "dhaka", "chattogram", "rajshahi", "khulna", "barishal", "sylhet", "rangpur", "mymensingh"];

function EventForm({ e, onDone, onCancel }: { e: Ev | null; onDone: () => void; onCancel?: () => void }) {
  const [v, setV] = useState({
    title: e?.title || "", kind: e?.kind || "seminar", audience: e?.audience || "public", mode: e?.mode || "in_person",
    starts: toLocal(e?.starts_at), ends: toLocal(e?.ends_at), venue: e?.venue_name || "", address: e?.venue_address || "",
    city: e?.city || "", division: e?.division || "", online: e?.online_url || "", capacity: e?.capacity ? String(e.capacity) : "",
    feeMember: toTaka(e?.fee_member_poisha ?? 0), feePublic: toTaka(e?.fee_public_poisha), summary: e?.summary || "",
    description: e?.description || "", featured: e?.is_featured || false, opens: toLocal(e?.registration_opens_at), closes: toLocal(e?.registration_closes_at),
  });
  const [cover, setCover] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const s = (k: keyof typeof v) => (x: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setV({ ...v, [k]: x.target.value });
  const submit = async (x: React.FormEvent) => {
    x.preventDefault();
    if (v.ends <= v.starts) return toast("The end must be after the start");
    const body = {
      title: v.title.trim(), kind: v.kind, audience: v.audience, mode: v.mode, starts_at: fromLocal(v.starts), ends_at: fromLocal(v.ends),
      venue_name: v.venue.trim() || null, venue_address: v.address.trim() || null, city: v.city.trim() || null, division: v.division || null,
      online_url: v.online.trim() || null, capacity: v.capacity ? Number(v.capacity) : null, fee_member_poisha: toPoisha(v.feeMember) ?? 0,
      fee_public_poisha: v.audience === "public" ? toPoisha(v.feePublic) ?? 0 : null, summary: v.summary.trim() || null,
      description: v.description.trim() || null, is_featured: v.featured,
      registration_opens_at: fromLocal(v.opens), registration_closes_at: fromLocal(v.closes),
    };
    setBusy(true);
    try {
      const r = e
        ? await api<Ev>(`/v1/admin/events/${e.id}`, { method: "PATCH", json: body })
        : await api<Ev>("/v1/admin/events", { method: "POST", json: body });
      if (cover) {
        const fd = new FormData();
        fd.append("file", cover);
        await api(`/v1/admin/events/${r.id}/cover`, { method: "POST", body: fd });
      }
      toast(e ? "Event saved" : "Event added as a draft. Click Publish to put it on the website.");
      onDone();
    } catch (err) {
      fail(err, "Could not save the event");
    } finally {
      setBusy(false);
    }
  };
  return (
    <form onSubmit={submit}>
      <div className="grid g3">
        <F label="Title" wide><input className="field" required minLength={3} maxLength={160} value={v.title} onChange={s("title")} /></F>
        <F label="Type"><select className="field" value={v.kind} onChange={s("kind")}>{KINDS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></F>
        <F label="Who can join"><select className="field" value={v.audience} onChange={s("audience")}><option value="public">Everyone</option><option value="members_only">Members only</option></select></F>
        <F label="Where"><select className="field" value={v.mode} onChange={s("mode")}><option value="in_person">In person</option><option value="online">Online</option><option value="hybrid">In person and online</option></select></F>
        <F label="Starts (Bangladesh time)"><input className="field" required type="datetime-local" value={v.starts} onChange={s("starts")} /></F>
        <F label="Ends"><input className="field" required type="datetime-local" value={v.ends} onChange={s("ends")} /></F>
        <F label="Seats (empty = no limit)"><input className="field" type="number" min={1} value={v.capacity} onChange={s("capacity")} /></F>
        {v.mode !== "online" && <F label="Venue name"><input className="field" required maxLength={160} value={v.venue} onChange={s("venue")} /></F>}
        {v.mode !== "online" && <F label="Venue address"><input className="field" maxLength={300} value={v.address} onChange={s("address")} /></F>}
        {v.mode !== "online" && <F label="City"><input className="field" maxLength={80} value={v.city} onChange={s("city")} /></F>}
        <F label="Division"><select className="field" value={v.division} onChange={s("division")}>{DIVISIONS.map((d) => <option key={d} value={d}>{d ? d[0].toUpperCase() + d.slice(1) : "—"}</option>)}</select></F>
        {v.mode !== "in_person" && <F label="Online link (https://)"><input className="field" required maxLength={500} pattern="https://.*" value={v.online} onChange={s("online")} /></F>}
        <F label="Fee for members (taka, 0 = free)"><input className="field" type="number" min={0} step="0.01" value={v.feeMember} onChange={s("feeMember")} /></F>
        {v.audience === "public" && <F label="Fee for non-members (taka, 0 or empty = free)"><input className="field" type="number" min={0} step="0.01" value={v.feePublic} onChange={s("feePublic")} /></F>}
        <F label="Registration opens (optional)"><input className="field" type="datetime-local" value={v.opens} onChange={s("opens")} /></F>
        <F label="Registration closes (optional)"><input className="field" type="datetime-local" value={v.closes} onChange={s("closes")} /></F>
      </div>
      <F label="Short summary (shown on the card)"><input className="field" maxLength={300} value={v.summary} onChange={s("summary")} /></F>
      <F label="Full description"><textarea className="field" rows={5} maxLength={10000} value={v.description} onChange={s("description")} /></F>
      <label><input type="checkbox" checked={v.featured} onChange={(x) => setV({ ...v, featured: x.target.checked })} /> Feature on the home page</label>
      <FilePick label={e?.cover_url ? "Change cover image" : "Cover image"} accept="image/png,image/jpeg,image/webp" file={cover} onPick={setCover} hint="JPG, PNG or WebP" />
      <p style={{ display: "flex", gap: 8, marginTop: 12 }}>
        <button className="btn" disabled={busy}>{busy ? "Saving…" : e ? "Save changes" : "Add event"}</button>
        {onCancel && <button type="button" className="btn ghost" onClick={onCancel}>Cancel</button>}
      </p>
    </form>
  );
}

function Registrations({ e }: { e: Ev }) {
  const [rows] = useList<Reg>(`/v1/admin/events/${e.id}/registrations?limit=100`);
  return (
    <div className="card sm" style={{ margin: "10px 0" }}>
      <p style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}>
        <b>Registrations for {e.title}</b>
        <a className="mini" href={`${API_URL}/v1/admin/events/${e.id}/registrations.csv`}>Download CSV (Excel)</a>
      </p>
      <div style={{ overflowX: "auto" }}>
        <table>
          <thead><tr><th>Name</th><th>Email</th><th>Phone</th><th>Status</th><th>Ticket</th><th>Checked in</th></tr></thead>
          <tbody>
            {rows === null ? <tr><td colSpan={6}>Loading…</td></tr> : !rows.length ? <tr><td colSpan={6} className="mute">Nobody yet.</td></tr> : rows.map((r) => (
              <tr key={r.id}><td>{r.name}</td><td>{r.email}</td><td>{r.phone}</td><td>{r.status}</td><td>{r.ticket_code}</td><td>{r.checked_in_at ? showDate(r.checked_in_at) : ""}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function EventsTab() {
  const [rows, reload] = useList<Ev>("/v1/admin/events?limit=100");
  const [edit, setEdit] = useState<string | null>(null);
  const [regs, setRegs] = useState<string | null>(null);
  const act = (e: Ev, path: string, msg: string, json?: unknown) =>
    api(`/v1/admin/events/${e.id}/${path}`, { method: "POST", json: json ?? {} }).then(() => { toast(msg); reload(); }).catch((x) => fail(x, "Could not change the event"));
  return (
    <>
      <div className="card" style={{ marginBottom: 16 }}>
        <h3>Add an event</h3>
        <p className="mute" style={{ fontSize: 14 }}>New events are drafts. Click <b>Publish</b> to show them on Community → Events.</p>
        <EventForm key={rows?.length ?? 0} e={null} onDone={reload} />
      </div>
      <div className="card">
        <h3>Events</h3>
        {rows && !rows.length && <p className="mute">No events yet.</p>}
        {rows?.map((e) => (
          <div key={e.id}>
            {edit === e.id ? (
              <div className="card sm" style={{ margin: "10px 0" }}>
                <EventForm e={e} onDone={() => { setEdit(null); reload(); }} onCancel={() => setEdit(null)} />
              </div>
            ) : (
              <Row img={full(e.cover_url)} title={e.title} tag={<StatusTag s={e.status} />}
                sub={`${showDate(e.starts_at)} · ${e.fee_display} · ${e.registrations} registered`}>
                <Mini onClick={() => setEdit(e.id)}>Edit</Mini>
                {e.status === "draft" && <Mini kind="ok" onClick={() => act(e, "publish", "Event is on the website")}>Publish</Mini>}
                <Mini onClick={() => setRegs(regs === e.id ? null : e.id)}>Registrations</Mini>
                {e.status === "published" && new Date(e.ends_at) < new Date() && <Mini onClick={() => act(e, "complete", "Event marked as completed")}>Mark completed</Mini>}
                {(e.status === "draft" || e.status === "published") && (
                  <Mini kind="no" onClick={() => {
                    const reason = window.prompt("Why is the event cancelled? (shown to people who registered)");
                    if (reason && reason.trim().length >= 5) act(e, "cancel", "Event cancelled", { reason: reason.trim() });
                    else if (reason !== null) toast("Write a reason of at least 5 characters");
                  }}>Cancel event</Mini>
                )}
              </Row>
            )}
            {regs === e.id && <Registrations e={e} />}
          </div>
        ))}
      </div>
    </>
  );
}
