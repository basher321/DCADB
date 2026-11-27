import type { Metadata } from "next";
import { Empty, PageHead } from "@/components/sections";
import { getCommittees } from "@/lib/live";

export const metadata: Metadata = { title: "Committees" };

const KIND: Record<string, string> = { central: "Central", sub: "Sub-committee", divisional: "Divisional" };

export default async function Committees() {
  const rows = await getCommittees();
  return (
    <>
      <PageHead title="Committees" sub="Central, sub and divisional committees at work." />
      {rows.length ? (
        <div className="grid g3">
          {rows.map((c) => (
            <div className="card" key={c.slug}>
              <span className={"tag" + (c.kind === "central" ? "" : " w")}>{KIND[c.kind] || c.kind}</span>
              <h3 style={{ marginTop: 12 }}>{c.name}</h3>
              {c.description && <p className="mute">{c.description}</p>}
            </div>
          ))}
        </div>
      ) : (
        <Empty>Committees will be listed here.</Empty>
      )}
    </>
  );
}
