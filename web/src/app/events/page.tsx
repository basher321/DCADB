import type { Metadata } from "next";
import { EventGrid, PageHead } from "@/components/sections";

export const metadata: Metadata = { title: "Events" };

export default function Events() {
  return (
    <>
      <PageHead title="Events" sub="Conferences, workshops and meetings." />
      <EventGrid cols="g2" />
    </>
  );
}
