import type { Metadata } from "next";
import { EventGrid, PageHead } from "@/components/sections";
import { getEvents } from "@/lib/live";

export const metadata: Metadata = { title: "Events" };

export default async function Events() {
  const [upcoming, past] = await Promise.all([getEvents("upcoming"), getEvents("past")]);
  return (
    <>
      <PageHead title="Events" sub="Conferences, workshops and meetings." />
      <EventGrid events={upcoming.items} cols="g2" />
      {past.items.length > 0 && (
        <div className="sec">
          <h2>Past events</h2>
          <EventGrid events={past.items.slice(0, 6)} cols="g3" />
        </div>
      )}
    </>
  );
}
