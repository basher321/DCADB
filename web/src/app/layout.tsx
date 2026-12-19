import type { Metadata } from "next";
import { Bricolage_Grotesque, Hind_Siliguri } from "next/font/google";
import { Chat } from "@/components/chat";
import { Footer } from "@/components/footer";
import { Header } from "@/components/header";
import { PortalSection } from "@/components/sections";
import { Toast } from "@/components/toast";
import { API_URL } from "@/lib/api";
import { abs, getSettings, str } from "@/lib/live";
import "./globals.css";

const bricolage = Bricolage_Grotesque({ subsets: ["latin"], weight: ["400", "600", "800"], variable: "--font-bricolage" });
const hind = Hind_Siliguri({ subsets: ["bengali", "latin"], weight: ["400", "600"], variable: "--font-hind" });

export const metadata: Metadata = {
  metadataBase: new URL("https://dcaban.org"),
  title: { default: "DCAB — Data Center Association Bangladesh", template: "%s · DCAB" },
  description: "Connecting, verifying and representing data center professionals across Bangladesh.",
  icons: { icon: "/favicon.png" },
};

export default async function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const s = await getSettings();
  const logo = abs(str(s, "brand.logo_url")) || "/logo.png";
  const logoWhite = abs(str(s, "brand.logo_white_url")) || "/logo-white.png";
  const favicon = abs(str(s, "brand.favicon_url"));
  const colours = [
    str(s, "brand.primary_color") && `--o:${str(s, "brand.primary_color")}`,
    str(s, "brand.accent_color") && `--b:${str(s, "brand.accent_color")}`,
  ].filter(Boolean);
  return (
    <html lang="en" className={`${bricolage.variable} ${hind.variable}`}>
      <head>
        <link rel="preconnect" href={API_URL} />
        {favicon && <link rel="icon" href={favicon} />}
        {colours.length > 0 && <style>{`:root{${colours.join(";")}}`}</style>}
      </head>
      <body>
        <Header logo={logo} />
        <main id="app">{children}</main>
        <PortalSection portals={s["home.portals"]} image={abs(str(s, "home.portal_image"))} />
        <Footer logo={logoWhite} settings={s} />
        <Chat />
        <Toast />
      </body>
    </html>
  );
}
