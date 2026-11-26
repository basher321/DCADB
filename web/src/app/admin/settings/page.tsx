import type { Metadata } from "next";
import { PageHead } from "@/components/sections";
import { SettingsForm } from "./settings-form";

export const metadata: Metadata = { title: "Settings", robots: { index: false } };

export default function Page() {
  return (
    <>
      <PageHead title="Settings" sub="Email sending, SSLCommerz and manual payment details. Passwords are stored encrypted and never shown again." />
      <SettingsForm />
    </>
  );
}
