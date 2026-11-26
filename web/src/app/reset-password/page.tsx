import type { Metadata } from "next";
import { ResetForm } from "@/components/auth-forms";
import { PageHead } from "@/components/sections";

export const metadata: Metadata = { title: "Choose a new password", robots: { index: false } };

export default function Page() {
  return (
    <>
      <PageHead title="Choose a new password" sub="Choose the password you will use to sign in." />
      <ResetForm />
    </>
  );
}
