import type { Metadata } from "next";
import { PageHead } from "@/components/sections";
import { ApplyWizard } from "./wizard";

export const metadata: Metadata = { title: "Apply for membership" };

export default function Apply() {
  return (
    <>
      <PageHead title="Apply for membership" sub="Six steps. Corrections can be requested if eligibility fails." />
      <ApplyWizard />
    </>
  );
}
