import type { Metadata } from "next";
import { Empty, PageHead } from "@/components/sections";
import { FACEBOOK, LINKEDIN, YOUTUBE } from "@/components/footer";
import { getPage, getSettings } from "@/lib/live";

export const metadata: Metadata = { title: "About" };

export default async function About() {
  const [page, settings] = await Promise.all([getPage("about"), getSettings()]);
  const linkedin = ((settings.social as Record<string, string>) || {}).linkedin || LINKEDIN;
  const facebook = ((settings.social as Record<string, string>) || {}).facebook || FACEBOOK;
  const youtube = ((settings.social as Record<string, string>) || {}).youtube || YOUTUBE;
  return (
    <>
      <PageHead title={page?.title || "About the association"} sub={page?.summary || "Founded to connect and support professionals across the country."} />
      {page ? <div className="card prose" dangerouslySetInnerHTML={{ __html: page.body_html }} /> : <Empty>This page is being written.</Empty>}
      <p className="mute" style={{ marginTop: 16 }}>
        Follow us on{" "}
        <a href={linkedin} target="_blank" rel="noopener" style={{ color: "var(--b)", fontWeight: 600 }}>
          LinkedIn
        </a>
        ,{" "}
        <a href={facebook} target="_blank" rel="noopener" style={{ color: "var(--b)", fontWeight: 600 }}>
          Facebook
        </a>{" "}
        and{" "}
        <a href={youtube} target="_blank" rel="noopener" style={{ color: "var(--b)", fontWeight: 600 }}>
          YouTube
        </a>
        .
      </p>
    </>
  );
}
