import type { Metadata } from "next";
import { Empty, PageHead } from "@/components/sections";
import { abs, getPartners } from "@/lib/live";

export const metadata: Metadata = { title: "Partners" };

export default async function Partners() {
  const partners = await getPartners();
  return (
    <>
      <PageHead title="Partners" sub="Sponsors and institutional partners who support our work." />
      {partners.length ? (
        <div className="grid g4">
          {partners.map((p) => {
            const inner = p.logo_url ? <img loading="lazy" decoding="async" src={abs(p.logo_url)!} alt={p.name} style={{ maxHeight: 64, margin: "0 auto" }} /> : p.name;
            return (
              <div className="card sm" key={p.name} style={{ textAlign: "center", fontWeight: 800, fontSize: 18, color: "var(--navy)" }}>
                {p.website_url ? (
                  <a href={p.website_url} target="_blank" rel="noopener">
                    {inner}
                  </a>
                ) : (
                  inner
                )}
              </div>
            );
          })}
        </div>
      ) : (
        <Empty>Our partners will be listed here.</Empty>
      )}
    </>
  );
}
