import type { Metadata } from "next";
import { PageHead } from "@/components/sections";
import { ContentForm } from "./content-form";

export const metadata: Metadata = { title: "Website content", robots: { index: false } };

export default function Page() {
  return (
    <>
      <PageHead title="Website content" sub="Membership types and fees, events, news and notices, pages (About), publications, gallery, partners and partner organizations. Changes appear on the website within about a minute." />
      <ContentForm />
    </>
  );
}
