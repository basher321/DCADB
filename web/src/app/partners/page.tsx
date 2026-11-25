import type { Metadata } from "next";
import { PageHead } from "@/components/sections";

export const metadata: Metadata = { title: "Partners" };

const PARTNERS = ["Bangla Bank", "TechBridge", "National University", "Delta Insurance", "GreenWorks", "Civic Trust", "OpenLearn", "Metro Print"];

export default function Partners() {
  return (
    <>
      <PageHead title="Partners" sub="Sponsors and institutional partners who support our work." />
      <div className="grid g4">
        {PARTNERS.map((n) => (
          <div className="card sm" key={n} style={{ textAlign: "center", fontWeight: 800, fontSize: 18, color: "var(--navy)" }}>
            {n}
          </div>
        ))}
      </div>
    </>
  );
}
