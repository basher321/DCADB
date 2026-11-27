"use client";

import { useState } from "react";
import { toast } from "@/components/toast";
import { api } from "@/lib/api";
import { F, FilePick, Mini, Row, StatusTag, fail, full, showDate, slugify, uploadMedia, useList } from "./kit";

type Pub = { id: string; kind: string; title: string; issue_label: string | null; published_on: string | null; access: string; status: string; cover_url: string | null };
const KINDS: [string, string][] = [["journal", "Journal"], ["magazine", "Magazine"], ["report", "Report"], ["other", "Other"]];
const LABEL = Object.fromEntries(KINDS) as Record<string, string>;

function PubForm({ p, onDone, onCancel }: { p: Pub | null; onDone: () => void; onCancel?: () => void }) {
  const [v, setV] = useState({ kind: p?.kind || "report", title: p?.title || "", issue: p?.issue_label || "", date: p?.published_on || "", access: p?.access || "public" });
  const [cover, setCover] = useState<File | null>(null);
  const [pdf, setPdf] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const s = (k: keyof typeof v) => (x: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setV({ ...v, [k]: x.target.value });
  const submit = async (x: React.FormEvent) => {
    x.preventDefault();
    if (!p && !pdf) return toast("Choose the PDF file");
    setBusy(true);
    try {
      const body: Record<string, unknown> = { kind: v.kind, title: v.title.trim(), issue_label: v.issue.trim() || null, published_on: v.date || null, access: v.access };
      if (cover) body.cover_media_id = await uploadMedia(cover, v.title);
      if (pdf) body.pdf_media_id = await uploadMedia(pdf, v.title);
      if (p) await api(`/v1/admin/publications/${p.id}`, { method: "PATCH", json: body });
      else await api("/v1/admin/publications", { method: "POST", json: { ...body, slug: slugify(`${v.title} ${v.issue}`) } });
      toast(p ? "Saved" : "Added as a draft. Click Publish to put it on the website.");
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
        <F label="Title" wide><input className="field" required minLength={2} maxLength={200} value={v.title} onChange={s("title")} /></F>
        <F label="Type"><select className="field" value={v.kind} onChange={s("kind")}>{KINDS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></F>
        <F label="Issue, e.g. Vol. 1 No. 2 (optional)"><input className="field" maxLength={80} value={v.issue} onChange={s("issue")} /></F>
        <F label="Date (optional)"><input className="field" type="date" value={v.date} onChange={s("date")} /></F>
        <F label="Who can download"><select className="field" value={v.access} onChange={s("access")}><option value="public">Everyone</option><option value="members_only">Members only</option></select></F>
      </div>
      <FilePick label={p ? "Replace PDF" : "PDF file"} accept="application/pdf" file={pdf} onPick={setPdf} hint="up to 25 MB" />
      <FilePick label={p?.cover_url ? "Change cover image" : "Cover image (optional)"} accept="image/png,image/jpeg,image/webp" file={cover} onPick={setCover} hint="up to 5 MB" />
      <p style={{ display: "flex", gap: 8, marginTop: 12 }}>
        <button className="btn" disabled={busy}>{busy ? "Uploading…" : p ? "Save changes" : "Add publication"}</button>
        {onCancel && <button type="button" className="btn ghost" onClick={onCancel}>Cancel</button>}
      </p>
    </form>
  );
}

export function PubsTab() {
  const [rows, reload] = useList<Pub>("/v1/admin/publications");
  const [edit, setEdit] = useState<string | null>(null);
  const act = (p: Pub, a: "publish" | "archive") =>
    api(`/v1/admin/publications/${p.id}/${a}`, { method: "POST" }).then(() => { toast(a === "publish" ? "On the website" : "Archived"); reload(); }).catch((x) => fail(x, "Could not change"));
  return (
    <>
      <div className="card" style={{ marginBottom: 16 }}>
        <h3>Add a publication</h3>
        <p className="mute" style={{ fontSize: 14 }}>Shown on Resources → Publications. New items are drafts until you click <b>Publish</b>.</p>
        <PubForm key={rows?.length ?? 0} p={null} onDone={reload} />
      </div>
      <div className="card">
        <h3>Publications</h3>
        {rows && !rows.length && <p className="mute">Nothing yet.</p>}
        {rows?.map((p) =>
          edit === p.id ? (
            <div key={p.id} className="card sm" style={{ margin: "10px 0" }}>
              <PubForm p={p} onDone={() => { setEdit(null); reload(); }} onCancel={() => setEdit(null)} />
            </div>
          ) : (
            <Row key={p.id} img={full(p.cover_url)} title={p.title} tag={<StatusTag s={p.status} />}
              sub={[LABEL[p.kind] || p.kind, p.issue_label, p.published_on && showDate(p.published_on, false), p.access === "members_only" ? "Members only" : ""].filter(Boolean).join(" · ")}>
              <Mini onClick={() => setEdit(p.id)}>Edit</Mini>
              {p.status !== "published" && <Mini kind="ok" onClick={() => act(p, "publish")}>Publish</Mini>}
              {p.status === "published" && <Mini kind="no" onClick={() => act(p, "archive")}>Archive</Mini>}
            </Row>
          ),
        )}
      </div>
    </>
  );
}
