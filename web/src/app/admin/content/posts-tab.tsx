"use client";

import { useState } from "react";
import { toast } from "@/components/toast";
import { api } from "@/lib/api";
import { F, FilePick, Mini, Row, StatusTag, fail, full, showDate, slugify, uploadMedia, useList } from "./kit";

type Post = {
  id: string; slug: string; kind: string; title: string; summary: string | null; body_markdown: string; video_url: string | null;
  link_url: string | null; show_in_latest_updates: boolean; is_pinned: boolean; status: string; published_at: string | null;
  poster_url: string | null; attachment_url: string | null;
};
const KINDS: [string, string][] = [["news", "News"], ["notice", "Notice"], ["announcement", "Announcement"], ["blog", "Blog"], ["video", "Video"], ["post", "Post"]];
const LABEL = Object.fromEntries(KINDS) as Record<string, string>;

function PostForm({ p, onDone, onCancel }: { p: Post | null; onDone: () => void; onCancel?: () => void }) {
  const [v, setV] = useState({
    kind: p?.kind || "news", title: p?.title || "", summary: p?.summary || "", body: p?.body_markdown || "",
    video: p?.video_url || "", link: p?.link_url || "", latest: p?.show_in_latest_updates ?? true,
  });
  const [poster, setPoster] = useState<File | null>(null);
  const [pdf, setPdf] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const s = (k: keyof typeof v) => (x: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setV({ ...v, [k]: x.target.value });
  // Latest updates on the home page shows the picture, so the database accepts it only with one
  // (posts_latest_needs_poster); without a picture the item still goes on News and notices.
  const hasPicture = !!poster || !!p?.poster_url;
  const submit = async (x: React.FormEvent) => {
    x.preventDefault();
    setBusy(true);
    try {
      const body: Record<string, unknown> = {
        kind: v.kind, title: v.title.trim(), summary: v.summary.trim() || null, body_markdown: v.body,
        video_url: v.video.trim() || null, link_url: v.link.trim() || null, show_in_latest_updates: v.latest && hasPicture,
      };
      if (poster) body.poster_media_id = await uploadMedia(poster, v.title);
      if (pdf) body.attachment_media_id = await uploadMedia(pdf, v.title);
      if (p) await api(`/v1/admin/posts/${p.id}`, { method: "PATCH", json: body });
      else await api("/v1/admin/posts", { method: "POST", json: { ...body, slug: slugify(v.title) } });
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
        <F label="Type"><select className="field" value={v.kind} onChange={s("kind")}>{KINDS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></F>
        <F label="Title" wide><input className="field" required minLength={3} maxLength={200} value={v.title} onChange={s("title")} /></F>
      </div>
      <F label="Short summary"><input className="field" maxLength={400} value={v.summary} onChange={s("summary")} /></F>
      <F label="Full text (blank line = new paragraph)"><textarea className="field" rows={6} value={v.body} onChange={s("body")} /></F>
      <div className="grid g2">
        <F label="Video link (https://, optional)"><input className="field" maxLength={500} pattern="https://.*" value={v.video} onChange={s("video")} /></F>
        <F label="Link when clicked (https:// or /page, optional)"><input className="field" maxLength={500} value={v.link} onChange={s("link")} /></F>
      </div>
      <FilePick label={p?.poster_url ? "Change picture" : "Picture (poster 4:5, 800 × 1000)"} accept="image/png,image/jpeg,image/webp" file={poster} onPick={setPoster} hint="up to 5 MB" />
      <FilePick label={p?.attachment_url ? "Change PDF attachment" : "PDF attachment (optional)"} accept="application/pdf" file={pdf} onPick={setPdf} hint="up to 25 MB" />
      <label style={{ opacity: hasPicture ? 1 : 0.6 }}>
        <input type="checkbox" disabled={!hasPicture} checked={v.latest && hasPicture} onChange={(x) => setV({ ...v, latest: x.target.checked })} /> Show in Latest updates on the home page
        {!hasPicture && " (add a picture first; without one it still shows on News and notices)"}
      </label>
      <p style={{ display: "flex", gap: 8, marginTop: 12 }}>
        <button className="btn" disabled={busy}>{busy ? "Saving…" : p ? "Save changes" : "Add"}</button>
        {onCancel && <button type="button" className="btn ghost" onClick={onCancel}>Cancel</button>}
      </p>
    </form>
  );
}

export function PostsTab() {
  const [rows, reload] = useList<Post>("/v1/admin/posts?limit=100");
  const [edit, setEdit] = useState<string | null>(null);
  const act = (p: Post, a: string, msg: string) =>
    api(`/v1/admin/posts/${p.id}/${a}`, { method: "POST", json: {} }).then(() => { toast(msg); reload(); }).catch((x) => fail(x, "Could not change"));
  return (
    <>
      <div className="card" style={{ marginBottom: 16 }}>
        <h3>Add news, a notice or an update</h3>
        <p className="mute" style={{ fontSize: 14 }}>Shown on Resources → News and notices (and Latest updates). New items are drafts until you click <b>Publish</b>.</p>
        <PostForm key={rows?.length ?? 0} p={null} onDone={reload} />
      </div>
      <div className="card">
        <h3>News and notices</h3>
        {rows && !rows.length && <p className="mute">Nothing yet.</p>}
        {rows?.map((p) =>
          edit === p.id ? (
            <div key={p.id} className="card sm" style={{ margin: "10px 0" }}>
              <PostForm p={p} onDone={() => { setEdit(null); reload(); }} onCancel={() => setEdit(null)} />
            </div>
          ) : (
            <Row key={p.id} img={full(p.poster_url)} title={p.title} tag={<><StatusTag s={p.status} />{p.is_pinned && <span className="tag"> Pinned</span>}</>}
              sub={`${LABEL[p.kind] || p.kind}${p.published_at ? ` · ${showDate(p.published_at, false)}` : ""}`}>
              <Mini onClick={() => setEdit(p.id)}>Edit</Mini>
              {p.status !== "published" && <Mini kind="ok" onClick={() => act(p, "publish", "On the website")}>Publish</Mini>}
              {p.status === "published" && <Mini onClick={() => act(p, p.is_pinned ? "unpin" : "pin", p.is_pinned ? "Unpinned" : "Pinned to the top")}>{p.is_pinned ? "Unpin" : "Pin to top"}</Mini>}
              {p.status !== "archived" && <Mini kind="no" onClick={() => act(p, "archive", "Archived (taken off the website)")}>Archive</Mini>}
            </Row>
          ),
        )}
      </div>
    </>
  );
}
