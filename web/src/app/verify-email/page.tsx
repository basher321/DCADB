import type { Metadata } from "next";
import { VerifyEmail } from "@/components/auth-forms";
import { PageHead } from "@/components/sections";

export const metadata: Metadata = { title: "Confirm your email", robots: { index: false } };

export default function Page() {
  return (
    <>
      <PageHead title="Confirm your email" sub="One moment while we confirm your email address." />
      <VerifyEmail />
    </>
  );
}
