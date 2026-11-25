import type { Metadata } from "next";
import Link from "next/link";
import { PageHead } from "@/components/sections";
import { Plans } from "./plans";

export const metadata: Metadata = { title: "Membership" };

export default function Membership() {
  return (
    <>
      <PageHead title="Membership" sub="Types, eligibility, benefits and yearly fees." />
      <Plans />
      <p className="mute" style={{ marginTop: 16 }}>
        Ready?{" "}
        <Link href="/apply" style={{ color: "var(--g)", fontWeight: 600 }}>
          Apply online
        </Link>
      </p>
    </>
  );
}
