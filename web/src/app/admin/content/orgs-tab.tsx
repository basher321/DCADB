"use client";

import { useState } from "react";
import { toast } from "@/components/toast";
import { api } from "@/lib/api";
import { F, FilePick, Mini, Row, StatusTag, fail, full, uploadMedia, useList } from "./kit";

/** BE-20: the partner organization pages (/cab, /bdictpfc) with the BE-08 routes. */
type Fact = { label: string; value: string };
type Org = { id: string; slug: string; name: string; icon: string | null; accent: string; short_text: string; facts: Fact[]; website_url: string | null; status: string; image_url: string | null };

function OrgForm({ o, onDone, onCancel }: { o: Org; onDone: () => void; onCancel: () => void }) {
  const [v, setV] = useState({ name: o.name, icon: o.icon || "", accent: o.accent, text: o.short_text, url: o.website_url || "" });
  const [facts, setFacts] = useState<Fact[]>(o.facts.map((f) => ({ label: f.label || "", value: f.value || "" })));
  const [img, setImg] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const submit = async (x: React.FormEvent) => {
    x.preventDefault();
    const kept = facts.map((f) => ({ label: f.label.trim(), value: f.value.trim() })).filter((f) => f.label || f.value);
    if (kept.some((f) => !f.label || !f.value)) return toast("Each fact needs a label and a value");
    setBusy(true);
    try {
      const body: Record<string, unknown> = { name: v.name.trim(), icon: v.icon.trim() || null, accent: v.accent, short_text: v.text.trim(), facts: kept, website_url: v.url.trim() || null };
      if (img) body.image_media_id = await uploadMedia(img, `${v.name} picture`);
      await api(`/v1/admin/partner-organizations/${o.id}`, { method: "PATCH", json: body });
      toast("Saved. The website shows it within about a minute.");
      onDone();
    } catch (err) {
      fail(err, "Could not save");
    } finally {
      setBusy(false);
    }
  };
  return (
    <form onSubmit={submit} style={{ marginTop: 10 }}>
      <div className="grid g3">
        <F label="Name"><input className="field" required minLength={2} maxLength={160} value={v.name} onChange={(e) => setV({ ...v, name: e.target.value })} /></F>
        <F label="Icon (emoji, when there is no logo)"><input className="field" maxLength={8} value={v.icon} onChange={(e) => setV({ ...v, icon: e.target.value })} /></F>
        <F label="Colour"><select className="field" value={v.accent} onChange={(e) => setV({ ...v, accent: e.target.value })}><option value="navy">Blue</option><option value="teal">Green</option></select></F>
        <F label="Website (https://, optional)"><input className="field" maxLength={500} pattern="https://.*" value={v.url} onChange={(e) => setV({ ...v, url: e.target.value })} /></F>
        <F label="Description" wide><textarea className="field" rows={5} required minLength={10} maxLength={1500} value={v.text} onChange={(e) => setV({ ...v, text: e.target.value })} /></F>
      </div>
      <b style={{ fontSize: 14 }}>Facts (up to 12)</b>
      {facts.map((f, i) => (
        <div key={i} style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 6 }}>
          <input className="field" style={{ margin: 0, flex: "1 1 160px" }} placeholder="Label, for example Founder" maxLength={80} value={f.label} onChange={(e) => setFacts(facts.map((x, j) => (j === i ? { ...x, label: e.target.value } : x)))} />
          <input className="field" style={{ margin: 0, flex: "2 1 240px" }} placeholder="Value" maxLength={200} value={f.value} onChange={(e) => setFacts(facts.map((x, j) => (j === i ? { ...x, value: e.target.value } : x)))} />
          <Mini kind="no" onClick={() => setFacts(facts.filter((_, j) => j !== i))}>Remove</Mini>
        </div>
      ))}
      {facts.length < 12 && <p style={{ marginTop: 6 }}><Mini onClick={() => setFacts([...facts, { label: "", value: "" }])}>Add fact</Mini></p>}
      <FilePick label={o.image_url ? "Change picture" : "Picture"} accept="image/png,image/jpeg,image/webp" file={img} onPick={setImg} hint="The logo set in Settings > Brand is shown first when there is one" />
      <p style={{ display: "flex", gap: 8, marginTop: 12 }}>
        <button className="btn" disabled={busy}>{busy ? "Saving…" : "Save changes"}</button>
        <button type="button" className="btn ghost" onClick={onCancel}>Cancel</button>
      </p>
    </form>
  );
}

export function OrgsTab() {
  const [rows, reload] = useList<Org>("/v1/admin/partner-organizations");
  const [edit, setEdit] = useState<string | null>(null);
  return (
    <div className="card">
      <h3>Partner organizations</h3>
      <p className="mute" style={{ fontSize: 14 }}>The Cloud Association of Bangladesh and ICT Professional Friends Club pages.</p>
      {rows?.map((o) => (
        <div key={o.id}>
          <Row img={full(o.image_url)} title={o.name} sub={`/${o.slug}`} tag={<StatusTag s={o.status} />}>
            <Mini onClick={() => setEdit(edit === o.id ? null : o.id)}>{edit === o.id ? "Close" : "Edit"}</Mini>
          </Row>
          {edit === o.id && <OrgForm o={o} onDone={() => { setEdit(null); reload(); }} onCancel={() => setEdit(null)} />}
        </div>
      ))}
      {rows && !rows.length && <p className="mute">No partner organizations yet.</p>}
    </div>
  );
}
