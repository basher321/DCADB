import type { Metadata } from "next";
import { ResetForm } from "@/components/auth-forms";
import { PageHead } from "@/components/sections";

// Staff invites (BE-03) link here; choosing the password also activates the account.
export const metadata: Metadata = { title: "Set your password", robots: { index: false } };

export default function Page() {
  return (
    <>
      <PageHead title="Set your password" sub="Choose the password you will use to sign in to the DCAB staff portal." />
      <ResetForm />
    </>
  );
}
