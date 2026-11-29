import type { Metadata } from "next";
import { LeadershipGrid } from "@/components/leadership";
import { PageHead } from "@/components/sections";
import { getLeaders, getSettings, toLeadersWithEmpty } from "@/lib/live";

export const metadata: Metadata = { title: "Leadership" };

export default async function Leadership() {
  const [leaders, settings] = await Promise.all([getLeaders(), getSettings()]);
  return (
    <>
      <PageHead title="Leadership" sub="The people who guide the association." />
      <div style={{ textAlign: "center" }}>
        <LeadershipGrid leaders={toLeadersWithEmpty(leaders, settings)} />
      </div>
    </>
  );
}
