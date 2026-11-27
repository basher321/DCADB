import type { Metadata } from "next";
import { Empty, PageHead } from "@/components/sections";
import { abs, getPublications } from "@/lib/live";

export const metadata: Metadata = { title: "Publications" };

export default async function Publications() {
  const pubs = await getPublications();
  return (
    <>
      <PageHead title="Publications" sub="Journals, magazines and annual reports." />
      {pubs.length ? (
        <div className="grid g3">
          {pubs.map((p) => (
            <div className="card" key={p.slug}>
              <span className="tag w">{p.kind}</span>
              <h3 style={{ margin: "12px 0 4px" }}>{p.title}</h3>
              {p.issue_label && <p className="mute">{p.issue_label}</p>}
              <a className="mini" href={abs(p.pdf_url)!} target="_blank" rel="noopener" style={{ display: "inline-block", marginTop: 10 }}>
                {p.access === "members" ? "Download PDF (members)" : "Download PDF"}
              </a>
            </div>
          ))}
        </div>
      ) : (
        <Empty>Publications will be listed here.</Empty>
      )}
    </>
  );
}
