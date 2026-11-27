"use client";

import { useState } from "react";
import { initials, type Leader } from "@/lib/data";
import { Lightbox } from "./lightbox";

const Photo = ({ p }: { p: Leader }) => (
  <div className="ld-ph">
    {p.img ? <img src={p.img} alt={p.name} /> : <span>{initials(p.name)}</span>}
  </div>
);

/** Leadership grouped by position (Founder & President, Sr. Vice President, ... Founding Members, in the order
 *  the API gives), each group under its own heading, up to 4 per row, each with a "View Profile" popup. */
export function LeadershipGrid({ leaders: LEADERS }: { leaders: Leader[] }) {
  const [open, setOpen] = useState<number | null>(null);
  const rows: [number, number][] = [];
  LEADERS.forEach((l, i) => {
    if (i && LEADERS[i - 1].role === l.role) rows[rows.length - 1][1] = i + 1;
    else rows.push([i, i + 1]);
  });
  const p = open === null ? null : LEADERS[open];
  if (!LEADERS.length)
    return (
      <div className="card empty">The leadership will be announced here.</div>
    );
  return (
    <>
      {rows.map(([a, b]) => (
        <section key={a} aria-label={LEADERS[a].role}>
          <h3 style={{ margin: "26px 0 14px" }}>{LEADERS[a].role}</h3>
          <div className="ld-row">
            {LEADERS.slice(a, b).map((l, k) => (
              <div className="ld-c" key={a + k}>
                <Photo p={l} />
                <div className="ld-n">{l.name}</div>
                <div className="ld-r">{l.role}</div>
                <span className="ld-t">{l.tag || ""}</span>
                <button
                  type="button"
                  className="ld-b"
                  onClick={() => setOpen(a + k)}
                >
                  View Profile →
                </button>
              </div>
            ))}
          </div>
        </section>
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
