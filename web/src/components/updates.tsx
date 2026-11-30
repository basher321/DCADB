"use client";

import Link from "next/link";
import { useState } from "react";
import type { Update } from "@/lib/data";
import { Lightbox } from "./lightbox";

/** "Latest updates" poster grid; videos with a URL open in a popup player. */
export function Updates({ items: UPDATES }: { items: Update[] }) {
  const [video, setVideo] = useState<string | null>(null);
  if (!UPDATES.length) return <div className="card empty">News and updates will appear here soon.</div>;
  return (
    <>
      <div className="up-grid">
        {UPDATES.map((u, i) => {
          const isVideo = u.kind === "Video";
          const inner = (
            <>
              <div className="up-img">
                <img
                  src={u.img}
                  alt={u.title}
                  loading="lazy"
                  // DB-21: a post without a picture shows the whole (wide) DCAB logo, not a cropped one
                  style={u.img === "/logo.png" ? { objectFit: "contain", padding: 24, background: "#fff" } : undefined}
                />
                <span className="up-badge">{u.kind}</span>
                {isVideo && (
                  <span className="up-play" aria-hidden="true">
                    ▶
                  </span>
                )}
              </div>
              <div className="up-meta">{u.date}</div>
              <div className="up-t">{u.title}</div>
            </>
          );
          return isVideo && u.video ? (
            <button key={i} type="button" className="up" onClick={() => setVideo(u.video!)}>
              {inner}
            </button>
          ) : (
            <Link key={i} className="up" href={u.href || "#"}>
              {inner}
            </Link>
          );
        })}
      </div>
      {video && (
        <Lightbox onClose={() => setVideo(null)}>
          <video src={video} controls autoPlay playsInline />
        </Lightbox>
      )}
    </>
  );
}
