"use client";

import Link from "next/link";
import { useState } from "react";
import type { Update } from "@/lib/data";
import { Lightbox } from "./lightbox";

/** "Latest updates" card grid (picture optional); videos with a URL open in a popup player. */
export function Updates({ items: UPDATES }: { items: Update[] }) {
  const [video, setVideo] = useState<string | null>(null);
  if (!UPDATES.length) return <div className="card empty">News and updates will appear here soon.</div>;
  return (
    <>
      <div className="up-grid">
        {UPDATES.map((u, i) => {
          const isVideo = u.kind === "Video";
          // A picture is optional: without one the card shows only the type, date and title (no empty box).
          const inner = u.img ? (
            <>
              <div className="up-img">
                <img src={u.img} alt={u.title} loading="lazy" />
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
          ) : (
            <>
              <div className="up-head">
                {isVideo && (
                  <span className="up-play sm" aria-hidden="true">
                    ▶
                  </span>
                )}
                <span className="up-badge">{u.kind}</span>
                <span className="up-meta">{u.date}</span>
              </div>
              <div className="up-t">{u.title}</div>
            </>
          );
          const cls = "up" + (u.img ? "" : " noimg");
          return isVideo && u.video ? (
            <button key={i} type="button" className={cls} onClick={() => setVideo(u.video!)}>
              {inner}
            </button>
          ) : (
            <Link key={i} className={cls} href={u.href || "#"}>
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
