import type { Metadata } from "next";
import { Empty, PageHead } from "@/components/sections";
import { getPage } from "@/lib/live";

export const metadata: Metadata = { title: "About" };

export default async function About() {
  const page = await getPage("about");
  return (
    <>
      <PageHead title={page?.title || "About the association"} sub={page?.summary || "Founded to connect and support professionals across the country."} />
      {page ? <div className="card prose" dangerouslySetInnerHTML={{ __html: page.body_html }} /> : <Empty>This page is being written.</Empty>}
    </>
  );
}
