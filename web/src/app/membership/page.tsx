import type { Metadata } from "next";
import Link from "next/link";
import { PageHead } from "@/components/sections";
import { getCategories } from "@/lib/live";
import { Plans } from "./plans";

export const metadata: Metadata = { title: "Membership" };

export default async function Membership() {
  const categories = await getCategories();
  return (
    <>
      <PageHead title="Membership" sub="Types, eligibility, benefits and yearly fees." />
      <Plans categories={categories} />
      <p className="mute" style={{ marginTop: 16 }}>
        Ready?{" "}
        <Link href="/apply" style={{ color: "var(--g)", fontWeight: 600 }}>
          Apply online
        </Link>
      </p>
    </>
  );
}
