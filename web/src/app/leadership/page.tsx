import type { Metadata } from "next";
import { LeadershipGrid } from "@/components/leadership";
import { PageHead } from "@/components/sections";

export const metadata: Metadata = { title: "Leadership" };

export default function Leadership() {
  return (
    <>
      <PageHead title="Leadership" sub="The people who guide the association." />
      <LeadershipGrid />
    </>
  );
}
