import type { Metadata } from "next";
import { ForgotForm } from "@/components/auth-forms";
import { PageHead } from "@/components/sections";

export const metadata: Metadata = { title: "Forgot password", robots: { index: false } };

export default function Page() {
  return (
    <>
      <PageHead title="Forgot password" sub="We will email you a link to choose a new password." />
      <ForgotForm />
    </>
  );
}
