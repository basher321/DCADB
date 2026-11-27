"use client";

import { useEffect, useState } from "react";
import { toast } from "@/components/toast";
import { API_URL, api } from "@/lib/api";

/** Shared pieces of the Website content tabs. */

export const full = (u: string | null | undefined) => (!u ? "" : u.startsWith("/") ? `${API_URL}${u}` : u);
export const fail = (e: unknown, msg: string) => toast(e instanceof Error ? e.message : msg);

/** A list from the API; `reload` fetches it again. */
export function useList<T>(path: string): [T[] | null, () => void] {
  const [rows, setRows] = useState<T[] | null>(null);
  const [v, setV] = useState(0);
  useEffect(() => {
    let live = true;
    api<T[] | { items: T[] }>(path)
      .then((r) => live && setRows(Array.isArray(r) ? r : r.items))
      .catch((e) => {
        fail(e, "Could not load the list");
        if (live) setRows([]);
      });
    return () => {
      live = false;
    };
  }, [path, v]);
  return [rows, () => setV((x) => x + 1)];
}

/** Upload a file to the media library; returns its id. Images up to 5 MB, PDFs 25 MB, MP4 videos 200 MB. */
export async function uploadMedia(file: File, alt: string): Promise<string> {
  const fd = new FormData();
  fd.append("file", file);
  fd.append("alt_text", alt.slice(0, 300));
  return (await api<{ id: string }>("/v1/admin/media", { method: "POST", body: fd })).id;
}

/** A web address part made from a title: "AGM 2026!" -> "agm-2026". */
export const slugify = (s: string) =>
  s
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 80) || `item-${Date.now().toString(36)}`;

/** Dates and times are typed in Bangladesh time. */
export const toLocal = (iso: string | null | undefined) =>
  !iso ? "" : new Date(iso).toLocaleString("sv-SE", { timeZone: "Asia/Dhaka", hour12: false }).replace(" ", "T").slice(0, 16);
export const fromLocal = (v: string) => (v ? `${v}:00+06:00` : null);
export const showDate = (iso: string | null | undefined, time = true) =>
  !iso
    ? ""
    : new Date(iso).toLocaleString("en-GB", { timeZone: "Asia/Dhaka", day: "2-digit", month: "short", year: "numeric", ...(time ? { hour: "2-digit", minute: "2-digit" } : {}) });

/** Money is typed in taka and stored in poisha. */
export const toTaka = (p: number | null | undefined) => (p === null || p === undefined ? "" : String(p / 100));
export const toPoisha = (t: string) => (t.trim() === "" ? null : Math.round(Number(t) * 100));

export function F({ label, children, wide }: { label: string; children: React.ReactNode; wide?: boolean }) {
  return (
    <label style={{ display: "block", gridColumn: wide ? "1 / -1" : undefined }}>
      <span className="mute" style={{ fontSize: 13 }}>{label}</span>
      {children}
    </label>
  );
}

export function FilePick({ label, accept, file, onPick, hint }: { label: string; accept: string; file: File | null; onPick: (f: File | null) => void; hint?: string }) {
  return (
    <div style={{ margin: "6px 0" }}>
      <label className="btn ghost" style={{ margin: 0, padding: "8px 14px", fontSize: 14 }}>
        {file ? `Change: ${file.name.slice(0, 40)}` : label}
        <input
          type="file"
          accept={accept}
          hidden
          onChange={(e) => {
            onPick(e.target.files?.[0] || null);
            e.target.value = "";
          }}
        />
      </label>
      {hint && <span className="mute" style={{ fontSize: 12, marginLeft: 10 }}>{hint}</span>}
    </div>
  );
}

export function Row({ img, title, sub, tag, children }: { img?: string; title: React.ReactNode; sub?: React.ReactNode; tag?: React.ReactNode; children?: React.ReactNode }) {
  return (
    <div style={{ display: "flex", gap: 12, alignItems: "center", padding: "10px 0", borderBottom: "1px solid var(--line)", flexWrap: "wrap" }}>
      {img !== undefined && (
        <div style={{ width: 64, height: 48, borderRadius: 10, overflow: "hidden", background: "var(--o2)", flex: "none" }}>
          {img && <img src={img} alt="" style={{ width: "100%", height: "100%", objectFit: "cover" }} />}
        </div>
      )}
      <div style={{ flex: 1, minWidth: 180 }}>
        <b>{title}</b> {tag}
        {sub && <div className="mute" style={{ fontSize: 13 }}>{sub}</div>}
      </div>
      <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>{children}</div>
    </div>
  );
}

export const StatusTag = ({ s }: { s: string }) => (
  <span className={"tag" + (s === "published" || s === "active" ? "" : s === "cancelled" || s === "archived" ? " b" : " w")}>
    {{ draft: "Draft (not on website)", published: "On the website", archived: "Archived", cancelled: "Cancelled", completed: "Completed", active: "On the website", hidden: "Hidden" }[s] || s}
  </span>
);

export const Mini = ({ onClick, children, kind }: { onClick: () => void; children: React.ReactNode; kind?: "ok" | "no" }) => (
  <button type="button" className={"mini" + (kind ? ` ${kind}` : "")} onClick={onClick}>
    {children}
  </button>
);
