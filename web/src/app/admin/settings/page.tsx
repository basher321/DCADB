import type { Metadata } from "next";
import { PageHead } from "@/components/sections";
import { SettingsForm } from "./settings-form";

export const metadata: Metadata = { title: "Settings", robots: { index: false } };

export default function Page() {
  return (
    <>
      <PageHead title="Settings" sub="Brand, home banners, certificate signature, payments, email and the AI assistant. Passwords and keys are stored encrypted and never shown again." />
      <SettingsForm />
    </>
  );
}
