"use client";

import { useState } from "react";
import { toast } from "@/components/toast";
import { api } from "@/lib/api";
import { F, FilePick, Mini, Row, StatusTag, fail, full, uploadMedia, useList } from "./kit";

type Partner = { id: string; name: string; tier: string; website_url: string | null; display_order: number; is_active: boolean; logo_url: string | null };
const TIERS: [string, string][] = [["sponsor", "Sponsor"], ["institutional", "Institutional"], ["media", "Media"], ["other", "Other"]];
const LABEL = Object.fromEntries(TIERS) as Record<string, string>;

function PartnerForm({ p, onDone, onCancel }: { p: Partner | null; onDone: () => void; onCancel?: () => void }) {
  const [v, setV] = useState({ name: p?.name || "", tier: p?.tier || "sponsor", url: p?.website_url || "", order: p ? String(p.display_order) : "" });
  const [logo, setLogo] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const submit = async (x: React.FormEvent) => {
    x.preventDefault();
    setBusy(true);
    try {
      const body: Record<string, unknown> = { name: v.name.trim(), tier: v.tier, website_url: v.url.trim() || null };
      if (v.order) body.display_order = Number(v.order);
      if (logo) body.logo_media_id = await uploadMedia(logo, `${v.name} logo`);
      if (p) await api(`/v1/admin/partners/${p.id}`, { method: "PATCH", json: body });
      else await api("/v1/admin/partners", { method: "POST", json: body });
      toast(p ? "Saved" : "Partner added");
      onDone();
    } catch (err) {
      fail(err, "Could not save");
    } finally {
      setBusy(false);
    }
  };
  return (
    <form onSubmit={submit}>
      <div className="grid g3">
        <F label="Name"><input className="field" required minLength={2} maxLength={120} value={v.name} onChange={(e) => setV({ ...v, name: e.target.value })} /></F>
        <F label="Type"><select className="field" value={v.tier} onChange={(e) => setV({ ...v, tier: e.target.value })}>{TIERS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></F>
        <F label="Website (https://, optional)"><input className="field" maxLength={500} pattern="https://.*" value={v.url} onChange={(e) => setV({ ...v, url: e.target.value })} /></F>
        {p && <F label="Order (small first)"><input className="field" type="number" min={1} value={v.order} onChange={(e) => setV({ ...v, order: e.target.value })} /></F>}
      </div>
      <FilePick label={p?.logo_url ? "Change logo" : "Logo"} accept="image/png,image/jpeg,image/webp" file={logo} onPick={setLogo} hint="PNG with transparent background works best" />
      <p style={{ display: "flex", gap: 8, marginTop: 12 }}>
        <button className="btn" disabled={busy}>{busy ? "Saving…" : p ? "Save changes" : "Add partner"}</button>
        {onCancel && <button type="button" className="btn ghost" onClick={onCancel}>Cancel</button>}
      </p>
    </form>
  );
}

export function PartnersTab() {
  const [rows, reload] = useList<Partner>("/v1/admin/partners");
  const [edit, setEdit] = useState<string | null>(null);
  const toggle = (p: Partner) =>
    api(`/v1/admin/partners/${p.id}`, { method: "PATCH", json: { is_active: !p.is_active } }).then(() => { toast(p.is_active ? "Hidden" : "On the website"); reload(); }).catch((e) => fail(e, "Could not change"));
  return (
    <>
      <div className="card" style={{ marginBottom: 16 }}>
        <h3>Add a partner</h3>
        <p className="mute" style={{ fontSize: 14 }}>Shown on Resources → Partners.</p>
        <PartnerForm key={rows?.length ?? 0} p={null} onDone={reload} />
      </div>
      <div className="card">
        <h3>Partners</h3>
        {rows && !rows.length && <p className="mute">No partners yet.</p>}
        {rows?.map((p) =>
          edit === p.id ? (
            <div key={p.id} className="card sm" style={{ margin: "10px 0" }}>
              <PartnerForm p={p} onDone={() => { setEdit(null); reload(); }} onCancel={() => setEdit(null)} />
            </div>
          ) : (
            <Row key={p.id} img={full(p.logo_url)} title={p.name} tag={<StatusTag s={p.is_active ? "active" : "hidden"} />} sub={`${LABEL[p.tier] || p.tier}${p.website_url ? ` · ${p.website_url}` : ""}`}>
              <Mini onClick={() => setEdit(p.id)}>Edit</Mini>
              <Mini kind={p.is_active ? "no" : "ok"} onClick={() => toggle(p)}>{p.is_active ? "Hide from website" : "Show on website"}</Mini>
            </Row>
          ),
        )}
      </div>
    </>
  );
}
