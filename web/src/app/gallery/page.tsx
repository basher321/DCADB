"use client";

import { useState } from "react";
import { PageHead } from "@/components/sections";

const TILES = [
  ["Photos", "AGM 2025", "#13294b,#1b6b5f"],
  ["Videos", "Conference keynote", "#1b6b5f,#f0a73a"],
  ["Photos", "Workshop day", "#2d4a8a,#13294b"],
  ["Media", "Press coverage", "#f0a73a,#1b6b5f"],
  ["Photos", "Annual dinner", "#1b6b5f,#13294b"],
  ["Videos", "Member stories", "#13294b,#f0a73a"],
];

export default function Gallery() {
  const [f, setF] = useState("All");
  return (
    <>
      <title>Gallery · DCAB</title>
      <PageHead title="Gallery" sub="Photos, videos and media from our community." />
      <div className="chips">
        {["All", "Photos", "Videos", "Media"].map((c) => (
          <button key={c} type="button" className={"chip" + (c === f ? " on" : "")} onClick={() => setF(c)}>
            {c}
          </button>
        ))}
      </div>
      <div className="grid g3">
        {TILES.filter((t) => f === "All" || t[0] === f).map((t) => (
          <div key={t[1]} className="tile" style={{ background: `linear-gradient(135deg,${t[2]})` }}>
            {t[1]}
          </div>
        ))}
      </div>
    </>
  );
}
