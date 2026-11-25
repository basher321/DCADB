import type { Metadata } from "next";
import { OrgPage } from "@/components/org-page";

export const metadata: Metadata = { title: "Cloud Association of Bangladesh" };

export default function Page() {
  return <OrgPage k="cab" />;
}
