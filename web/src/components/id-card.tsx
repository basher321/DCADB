"use client";

import { useMemo, useRef } from "react";

/** Decorative pseudo-QR (same algorithm as the prototype). Replace with a real QR once IDs are live. */
export function PseudoQR({ seed }: { seed: string }) {
  const rects = useMemo(() => {
    let h = 0;
    for (const c of seed) h = (h * 31 + c.charCodeAt(0)) >>> 0;
    const n = 21;
    const out: [number, number][] = [];
    for (let y = 0; y < n; y++)
      for (let x = 0; x < n; x++) {
        if ((x < 8 && y < 8) || (x > 12 && y < 8) || (x < 8 && y > 12)) continue;
        h = (h * 1103515245 + 12345) >>> 0;
        if ((h >>> 16) & 1) out.push([x, y]);
      }
    return out;
  }, [seed]);
  const finder = (x: number, y: number) => (
    <g key={`${x}-${y}`}>
      <rect x={x} y={y} width="7" height="7" />
      <rect x={x + 1} y={y + 1} width="5" height="5" fill="#fff" />
      <rect x={x + 2} y={y + 2} width="3" height="3" />
    </g>
  );
  return (
    <svg viewBox="0 0 21 21" width="100%" height="100%" shapeRendering="crispEdges" aria-hidden="true">
      {rects.map(([x, y]) => (
        <rect key={`${x}.${y}`} x={x} y={y} width="1" height="1" />
      ))}
      {finder(0, 0)}
      {finder(14, 0)}
      {finder(0, 14)}
    </svg>
  );
}

/** The home page shows a sample card; the member portal passes the real digital ID (with its QR SVG). */
export function IdCard({
  big = false,
  name = "Your name",
  memberNo = "DCAB-2026-00001",
  category = "Your category",
  status = "Sample digital ID",
  qrSvg,
}: {
  big?: boolean;
  name?: string;
  memberNo?: string;
  category?: string;
  status?: string;
  qrSvg?: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const id = memberNo;
  return (
    <div
      className="idcard"
      ref={ref}
      onPointerMove={(e) => {
        const c = ref.current!;
        const r = c.getBoundingClientRect();
        c.style.transform = `perspective(800px) rotateY(${((e.clientX - r.left) / r.width - 0.5) * 12}deg) rotateX(${-((e.clientY - r.top) / r.height - 0.5) * 12}deg)`;
      }}
      onPointerLeave={() => ref.current && (ref.current.style.transform = "")}
    >
      <div className="row">
        <div>
          <small>Member</small>
          <b>{name}</b>
          <small style={{ marginTop: 12 }}>Member ID</small>
          <b>{id}</b>
        </div>
        <div className="qr" style={big ? { width: 130, height: 130 } : undefined}>
          {qrSvg ? <span style={{ display: "block", width: "100%", height: "100%" }} dangerouslySetInnerHTML={{ __html: qrSvg }} /> : <PseudoQR seed={id} />}
        </div>
      </div>
      <div className="row" style={{ marginTop: 22, alignItems: "flex-end" }}>
        <div>
          <small>Category</small>
          <b>{category}</b>
        </div>
        <span className="tag">{status}</span>
      </div>
    </div>
  );
}
