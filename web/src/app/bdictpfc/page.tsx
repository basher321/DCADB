import type { Metadata } from "next";
import { OrgPage } from "@/components/org-page";

export const metadata: Metadata = { title: "Bangladesh ICT Professional Friends Club" };

export default function Page() {
  return <OrgPage k="bitpfc" />;
}
