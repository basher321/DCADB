"use client";

import { useState } from "react";
import { toast } from "@/components/toast";
import { api } from "@/lib/api";
import { F, Mini, Row, StatusTag, fail, useList } from "./kit";

/** BE-20: edit website pages such as About (title, summary, Markdown text) with the BE-08 routes. */
type Page = { id: string; slug: string; title: string; summary: string | null; body_markdown: string; status: string; updated_at: string };

function PageForm({ p, onDone, onCancel }: { p: Page; onDone: () => void; onCancel: () => void }) {
  const [v, setV] = useState({ title: p.title, summary: p.summary || "", body: p.body_markdown });
  const [busy, setBusy] = useState(false);
  const submit = async (x: React.FormEvent) => {
    x.preventDefault();
    setBusy(true);
    try {
      await api(`/v1/admin/pages/${p.id}`, { method: "PATCH", json: { title: v.title.trim(), summary: v.summary.trim() || null, body_markdown: v.body } });
      toast(p.status === "published" ? "Saved. The website shows it within about a minute." : "Saved");
      onDone();
    } catch (err) {
      fail(err, "Could not save");
    } finally {
      setBusy(false);
    }
  };
  return (
    <form onSubmit={submit} style={{ marginTop: 10 }}>
      <div className="grid g2">
        <F label="Title"><input className="field" required minLength={2} maxLength={160} value={v.title} onChange={(e) => setV({ ...v, title: e.target.value })} /></F>
        <F label="Line under the title"><input className="field" maxLength={300} value={v.summary} onChange={(e) => setV({ ...v, summary: e.target.value })} /></F>
        <F label="Text (Markdown: ## heading, **bold**, - list, [link](https://...))" wide>
          <textarea className="field" rows={16} maxLength={100000} value={v.body} onChange={(e) => setV({ ...v, body: e.target.value })} />
        </F>
      </div>
      <p style={{ display: "flex", gap: 8, marginTop: 12 }}>
        <button className="btn" disabled={busy}>{busy ? "Saving…" : "Save changes"}</button>
        <button type="button" className="btn ghost" onClick={onCancel}>Cancel</button>
      </p>
    </form>
  );
}

export function PagesTab() {
  const [rows, reload] = useList<Page>("/v1/admin/pages");
  const [edit, setEdit] = useState<string | null>(null);
  const status = (p: Page, to: "publish" | "archive") =>
    api(`/v1/admin/pages/${p.id}/${to}`, { method: "POST" })
      .then(() => {
        toast(to === "publish" ? "On the website" : "Taken off the website");
        reload();
      })
      .catch((e) => fail(e, "Could not change"));
  return (
    <div className="card">
      <h3>Pages</h3>
      <p className="mute" style={{ fontSize: 14 }}>Pages such as About. Changes appear on the website within about a minute.</p>
      {rows?.map((p) => (
        <div key={p.id}>
          <Row title={p.title} sub={`/${p.slug}`} tag={<StatusTag s={p.status} />}>
            <Mini onClick={() => setEdit(edit === p.id ? null : p.id)}>{edit === p.id ? "Close" : "Edit"}</Mini>
            {p.status !== "published" && <Mini kind="ok" onClick={() => status(p, "publish")}>Put on website</Mini>}
            {p.status === "published" && <Mini kind="no" onClick={() => status(p, "archive")}>Take off website</Mini>}
          </Row>
          {edit === p.id && <PageForm p={p} onDone={() => { setEdit(null); reload(); }} onCancel={() => setEdit(null)} />}
        </div>
      ))}
      {rows && !rows.length && <p className="mute">No pages yet.</p>}
    </div>
  );
}
