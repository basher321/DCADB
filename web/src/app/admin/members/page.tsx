import type { Metadata } from "next";
import { PageHead } from "@/components/sections";
import { MembersWhatsApp } from "./members-whatsapp";

export const metadata: Metadata = {
  title: "Member database",
  robots: { index: false },
};

export default function Page() {
  return (
    <>
      <PageHead
        title="Member database"
        sub="Message members on WhatsApp one by one: write the message once, then press WhatsApp next to each member and Send in WhatsApp."
      />
      <MembersWhatsApp />
    </>
  );
}
