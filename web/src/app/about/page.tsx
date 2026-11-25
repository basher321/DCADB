import type { Metadata } from "next";
import { PageHead } from "@/components/sections";

export const metadata: Metadata = { title: "About" };

const ITEMS = [
  ["History", "Established in 1994 by 42 founding members. Today we serve over a thousand professionals in eight divisions."],
  ["Mission", "Support members with recognition, learning and a trusted network."],
  ["Vision", "A verified, connected and well-represented professional community."],
  ["Objectives", "Set standards, share knowledge, represent members and serve society."],
];

export default function About() {
  return (
    <>
      <PageHead title="About the association" sub="Founded to connect and support professionals across the country." />
      <div className="grid g2">
        {ITEMS.map(([h, p]) => (
          <div className="card" key={h}>
            <h3>{h}</h3>
            <p className="mute" style={{ marginTop: 8 }}>
              {p}
            </p>
          </div>
        ))}
      </div>
    </>
  );
}
