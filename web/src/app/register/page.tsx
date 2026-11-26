import type { Metadata } from "next";
import { RegisterForm } from "@/components/auth-forms";
import { PageHead } from "@/components/sections";

export const metadata: Metadata = { title: "Create an account", robots: { index: false } };

export default function Page() {
  return (
    <>
      <PageHead title="Create an account" sub="Create your DCAB account, then apply for membership." />
      <RegisterForm />
    </>
  );
}
