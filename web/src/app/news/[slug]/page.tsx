import Link from "next/link";
import { notFound } from "next/navigation";
import { cacheLife } from "next/cache";
import { PageHead } from "@/components/sections";
import { API_URL } from "@/lib/api";
import { POSTS_LIFE, abs, fmtDate, type Post } from "@/lib/live";

// Each post page is rendered on request (its slug is only known at runtime).
export const instant = false;

async function getPost(slug: string): Promise<Post | null> {
  "use cache";
  cacheLife(POSTS_LIFE);
  try {
    const r = await fetch(`${API_URL}/v1/posts/${encodeURIComponent(slug)}`);
    return r.ok ? ((await r.json()) as Post) : null;
  } catch {
    return null;
  }
}

export default async function PostPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  const p = await getPost(slug);
  if (!p) notFound();
  return (
    <>
      <PageHead title={p.title} sub={fmtDate(p.published_at)} />
      <div className="card prose">
        {p.poster_url && (
          <img src={abs(p.poster_url)!} alt={p.poster_alt_text || p.title} style={{ maxWidth: 360, borderRadius: 14, marginBottom: 14 }} />
        )}
        {p.body_html ? <div dangerouslySetInnerHTML={{ __html: p.body_html }} /> : <p>{p.summary}</p>}
        {p.attachment_url && (
          <a className="btn g" href={abs(p.attachment_url)!} target="_blank" rel="noopener">
            Download attachment
          </a>
        )}
        <p style={{ marginTop: 16 }}>
          <Link href="/news">← All news</Link>
        </p>
      </div>
    </>
  );
}
