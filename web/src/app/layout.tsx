import type { Metadata } from "next";
import { Bricolage_Grotesque, Hind_Siliguri } from "next/font/google";
import { Chat } from "@/components/chat";
import { Footer } from "@/components/footer";
import { Header } from "@/components/header";
import { PortalSection } from "@/components/sections";
import { Toast } from "@/components/toast";
import "./globals.css";

const bricolage = Bricolage_Grotesque({ subsets: ["latin"], weight: ["400", "600", "800"], variable: "--font-bricolage" });
const hind = Hind_Siliguri({ subsets: ["bengali", "latin"], weight: ["400", "600"], variable: "--font-hind" });

export const metadata: Metadata = {
  metadataBase: new URL("https://dcaban.org"),
  title: { default: "DCAB — Data Center Association Bangladesh", template: "%s · DCAB" },
  description: "Connecting, verifying and representing data center professionals across Bangladesh.",
  icons: { icon: "/favicon.png" },
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className={`${bricolage.variable} ${hind.variable}`}>
      <body>
        <Header />
        <main id="app">{children}</main>
        <PortalSection />
        <Footer />
        <Chat />
        <Toast />
      </body>
    </html>
  );
}
