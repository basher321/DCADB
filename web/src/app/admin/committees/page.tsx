import type { Metadata } from "next";
import { PageHead } from "@/components/sections";
import { CommitteesForm } from "./committees-form";

export const metadata: Metadata = { title: "Committees and leadership", robots: { index: false } };

export default function Page() {
  return (
    <>
      <PageHead
        title="Committees and leadership"
        sub="Add each person serial-wise with name, position, photo and description. The executive (central) committee is shown on the Leadership page."
      />
      <CommitteesForm />
    </>
  );
}
