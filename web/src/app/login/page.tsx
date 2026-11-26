import type { Metadata } from "next";
import { LoginForm } from "@/components/auth-forms";
import { PageHead } from "@/components/sections";

export const metadata: Metadata = { title: "Sign in", robots: { index: false } };

export default function Page() {
  return (
    <>
      <PageHead title="Sign in" sub="Sign in to your member or admin account." />
      <LoginForm />
    </>
  );
}
