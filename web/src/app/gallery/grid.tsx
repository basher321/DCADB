"use client";

import { useState } from "react";
import { Lightbox } from "@/components/lightbox";
import { API_URL } from "@/lib/api";
import type { GalleryItem } from "@/lib/live";

const full = (u: string | null) => (!u ? undefined : u.startsWith("/") ? `${API_URL}${u}` : u);

export function GalleryGrid({ items }: { items: GalleryItem[] }) {
  const cats = ["All", ...Array.from(new Set(items.map((i) => i.category)))];
  const [f, setF] = useState("All");
  const [open, setOpen] = useState<GalleryItem | null>(null);
  if (!items.length) return <div className="card empty">Photos and videos will appear here.</div>;
  return (
    <>
      <div className="chips">
        {cats.map((c) => (
          <button key={c} type="button" className={"chip" + (c === f ? " on" : "")} onClick={() => setF(c)}>
            {c}
          </button>
        ))}
      </div>
      <div className="grid g3">
        {items
          .filter((t) => f === "All" || t.category === f)
          .map((t) => (
            <button key={t.id} type="button" className="tile" style={{ padding: 0, overflow: "hidden" }} onClick={() => setOpen(t)}>
              {t.kind === "video" ? (
                <video src={full(t.media_url)} muted preload="metadata" style={{ width: "100%", height: "100%", objectFit: "cover" }} />
              ) : (
                <img src={full(t.media_url)} alt={t.alt_text || t.title} loading="lazy" style={{ width: "100%", height: "100%", objectFit: "cover" }} />
              )}
            </button>
          ))}
      </div>
      {open && (
        <Lightbox onClose={() => setOpen(null)}>
          {open.kind === "video" ? (
            <video src={full(open.media_url)} controls autoPlay playsInline />
          ) : (
            <img src={full(open.media_url)} alt={open.alt_text || open.title} />
          )}
        </Lightbox>
      )}
    </>
  );
}
