import type { Metadata } from "next";
import { PageHead } from "@/components/sections";
import { NEWS } from "@/lib/data";

export const metadata: Metadata = { title: "News and notices" };

export default function News() {
  return (
    <>
      <PageHead title="News and notices" sub="Official announcements from the association." />
      <div className="card">
        {NEWS.map((n) => (
          <div key={n.title} style={{ padding: "14px 0", borderBottom: "1px solid var(--line)" }}>
            <span className={"tag" + (n.kind === "Notice" ? " w" : "")}>{n.kind}</span>{" "}
            <b style={{ marginLeft: 8 }}>{n.title}</b>
            <div className="mute" style={{ fontSize: 13, marginTop: 4 }}>
              {n.date}
            </div>
          </div>
        ))}
      </div>
    </>
  );
}
