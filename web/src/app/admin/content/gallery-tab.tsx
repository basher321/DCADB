"use client";

import { useState } from "react";
import { toast } from "@/components/toast";
import { api } from "@/lib/api";
import { F, FilePick, Mini, StatusTag, fail, full, uploadMedia, useList } from "./kit";

type Item = { id: string; category: string; title: string; media_id: string; taken_on: string | null; status: string };
const CATS: [string, string][] = [["photos", "Photos"], ["videos", "Videos"], ["media", "Media"]];

export function GalleryTab() {
  const [rows, reload] = useList<Item>("/v1/admin/gallery");
  const [v, setV] = useState({ category: "photos", title: "", date: "", publish: true });
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const add = async (x: React.FormEvent) => {
    x.preventDefault();
    if (!file) return toast("Choose a photo or video");
    setBusy(true);
    try {
      const media_id = await uploadMedia(file, v.title);
      await api("/v1/admin/gallery", { method: "POST", json: { category: v.category, title: v.title.trim(), media_id, taken_on: v.date || null, publish: v.publish } });
      toast(v.publish ? "Added to the gallery" : "Added as a draft");
      setV({ ...v, title: "", date: "" });
      setFile(null);
      reload();
    } catch (err) {
      fail(err, "Could not add");
    } finally {
      setBusy(false);
    }
  };
  const status = (i: Item, s: "published" | "archived") =>
    api(`/v1/admin/gallery/${i.id}`, { method: "PATCH", json: { status: s } }).then(() => { toast(s === "published" ? "On the website" : "Taken off the website"); reload(); }).catch((e) => fail(e, "Could not change"));
  return (
    <>
      <form className="card" style={{ marginBottom: 16 }} onSubmit={add}>
        <h3>Add to the gallery</h3>
        <p className="mute" style={{ fontSize: 14 }}>Shown on Resources → Gallery.</p>
        <div className="grid g3">
          <F label="Title / caption"><input className="field" required minLength={2} maxLength={160} value={v.title} onChange={(e) => setV({ ...v, title: e.target.value })} /></F>
          <F label="Section"><select className="field" value={v.category} onChange={(e) => setV({ ...v, category: e.target.value })}>{CATS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></F>
          <F label="Date taken (optional)"><input className="field" type="date" value={v.date} onChange={(e) => setV({ ...v, date: e.target.value })} /></F>
        </div>
        <FilePick label="Choose photo or video" accept="image/png,image/jpeg,image/webp,video/mp4" file={file} onPick={setFile} hint="photos up to 5 MB, MP4 videos up to 200 MB" />
        <label><input type="checkbox" checked={v.publish} onChange={(e) => setV({ ...v, publish: e.target.checked })} /> Show on the website now</label>
        <p style={{ marginTop: 12 }}><button className="btn" disabled={busy}>{busy ? "Uploading…" : "Add"}</button></p>
      </form>
      <div className="card">
        <h3>Gallery</h3>
        {rows && !rows.length && <p className="mute">Nothing yet.</p>}
        <div className="grid g4">
          {rows?.map((i) => (
            <div key={i.id} className="card sm">
              {i.category === "videos" ? (
                <video src={full(`/v1/media/${i.media_id}`)} muted preload="metadata" style={{ width: "100%", aspectRatio: "4/3", objectFit: "cover", borderRadius: 10 }} />
              ) : (
                <img src={full(`/v1/media/${i.media_id}`)} alt={i.title} style={{ width: "100%", aspectRatio: "4/3", objectFit: "cover", borderRadius: 10 }} />
              )}
              <p style={{ fontSize: 13, margin: "6px 0" }}>{i.title} <StatusTag s={i.status} /></p>
              {i.status === "published" ? <Mini kind="no" onClick={() => status(i, "archived")}>Take off website</Mini> : <Mini kind="ok" onClick={() => status(i, "published")}>Show on website</Mini>}
            </div>
          ))}
        </div>
      </div>
    </>
  );
}
