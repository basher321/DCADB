import type { Metadata } from "next";
import { PageHead } from "@/components/sections";
import { BulkEmailForm } from "./bulk-email-form";

export const metadata: Metadata = { title: "Bulk email", robots: { index: false } };

export default function Page() {
  return (
    <>
      <PageHead title="Bulk email" sub="Send one message to many members at once. The software sends no automatic emails to members; email goes out only when an admin or super admin sends it here." />
      <BulkEmailForm />
    </>
  );
}
