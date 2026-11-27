import type { Metadata } from "next";
import { StaffForm } from "@/components/auth-forms";
import { PageHead } from "@/components/sections";

export const metadata: Metadata = { title: "Staff sign in", robots: { index: false } };

export default function Page() {
  return (
    <>
      <PageHead title="Staff sign in" sub="For the DCAB super admin, admins and staff." />
      <StaffForm />
    </>
  );
}
