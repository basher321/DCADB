import type { Metadata } from "next";
import Link from "next/link";
import { Empty, PageHead } from "@/components/sections";
import { fmtDate, getPosts } from "@/lib/live";

export const metadata: Metadata = { title: "News and notices" };

export default async function News() {
  const { items } = await getPosts();
  return (
    <>
      <PageHead title="News and notices" sub="Official announcements from the association." />
      {items.length ? (
        <div className="card">
          {items.map((n) => (
            <Link key={n.slug} href={`/news/${n.slug}`} style={{ display: "block", padding: "14px 0", borderBottom: "1px solid var(--line)" }}>
              <span className={"tag" + (n.kind === "notice" ? " w" : "")}>{n.kind}</span> <b style={{ marginLeft: 8 }}>{n.title}</b>
              <div className="mute" style={{ fontSize: 13, marginTop: 4 }}>
                {fmtDate(n.published_at)}
                {n.summary ? ` · ${n.summary}` : ""}
              </div>
            </Link>
          ))}
        </div>
      ) : (
        <Empty>No news yet.</Empty>
      )}
    </>
  );
}
