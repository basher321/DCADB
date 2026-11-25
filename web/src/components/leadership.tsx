"use client";

import { useState } from "react";
import { LEADERS, initials, type Leader } from "@/lib/data";
import { Lightbox } from "./lightbox";

const Photo = ({ p }: { p: Leader }) => (
  <div className="ld-ph">{p.img ? <img src={p.img} alt={p.name} /> : <span>{initials(p.name)}</span>}</div>
);

/** Leadership pyramid: rows of 1 + 2 + 3 + 4, each with a "View Profile" popup. */
export function LeadershipGrid() {
  const [open, setOpen] = useState<number | null>(null);
  const rows = [
    [0, 1],
    [1, 3],
    [3, 6],
    [6, 10],
  ];
  const p = open === null ? null : LEADERS[open];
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
