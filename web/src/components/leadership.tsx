"use client";

import { useState } from "react";
import { initials, type Leader } from "@/lib/data";
import { Lightbox } from "./lightbox";

const Photo = ({ p }: { p: Leader }) => (
  <div className="ld-ph">{p.img ? <img src={p.img} alt={p.name} /> : <span>{initials(p.name)}</span>}</div>
);

/** Leadership pyramid: rows of 1 + 2 + 3 + 4, each with a "View Profile" popup. */
export function LeadershipGrid({ leaders: LEADERS }: { leaders: Leader[] }) {
  const [open, setOpen] = useState<number | null>(null);
  const rows: [number, number][] = [];
  for (let a = 0, size = 1; a < LEADERS.length; a += size, size = Math.min(size + 1, 4)) rows.push([a, a + size]);
  const p = open === null ? null : LEADERS[open];
  if (!LEADERS.length) return <div className="card empty">The leadership will be announced here.</div>;
  return (
    <>
      {rows.map(([a, b]) => (
        <div className="ld-row" key={a}>
          {LEADERS.slice(a, b).map((l, k) => (
            <div className="ld-c" key={a + k}>
              <Photo p={l} />
              <div className="ld-n">{l.name}</div>
              <div className="ld-r">{l.role}</div>
              <span className="ld-t">{l.tag || ""}</span>
              <button type="button" className="ld-b" onClick={() => setOpen(a + k)}>
                View Profile →
              </button>
            </div>
          ))}
        </div>
      ))}
      {p && (
        <Lightbox onClose={() => setOpen(null)} width="min(400px,100%)">
          <div className="ld-pop">
            <Photo p={p} />
            <div className="ld-n">{p.name}</div>
            <div className="ld-r">{p.role}</div>
            {p.tag && <span className="ld-t">{p.tag}</span>}
            {p.bio && <p>{p.bio}</p>}
            {p.email && <a href={`mailto:${p.email}`}>{p.email}</a>}
            {p.phone && <a href={`tel:${p.phone}`}>{p.phone}</a>}
          </div>
        </Lightbox>
      )}
    </>
  );
}
