import type { Metadata } from "next";
import { PageHead } from "@/components/sections";
import { SettingsForm } from "./settings-form";

export const metadata: Metadata = { title: "Settings", robots: { index: false } };

export default function Page() {
  return (
    <>
      <PageHead title="Settings" sub="Website: brand, home banners, home page, contact and social links (admins and super admins). Super admins also: certificate signature, payments, email and the AI assistant; passwords and keys are stored encrypted and never shown again." />
      <SettingsForm />
    </>
  );
}
