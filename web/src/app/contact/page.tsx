import type { Metadata } from "next";
import { PageHead } from "@/components/sections";
import { getSettings, str } from "@/lib/live";
import { ContactForm } from "./form";

export const metadata: Metadata = { title: "Contact" };

type Contact = { address?: string | null; email?: string | null; phone?: string | null };

export default async function Contact() {
  const s = await getSettings();
  const c = (s.contact as Contact) || {};
  const address = str(s, "contact.address") || c.address || "Dhaka, Bangladesh";
  const email = str(s, "contact.email") || c.email || "";
  const phone = str(s, "contact.phone") || c.phone || "";
  const hours = str(s, "contact.office_hours");
  const map = str(s, "contact.map_url");
  return (
    <>
      <PageHead title="Contact" sub="Offices, map and a direct message form." logo />
      <div className="grid g2">
        <ContactForm />
        <div>
          {map ? (
            <iframe className="map" src={map} title="Map of head office" loading="lazy" style={{ border: 0, width: "100%" }} />
          ) : (
            <div className="map">Map of head office</div>
          )}
          <div className="card sm" style={{ marginTop: 16 }}>
            <b>Head office</b>
            <p className="mute">
              {address}
              {(phone || hours) && <br />}
              {[phone, hours].filter(Boolean).join(" · ")}
              {email && (
                <>
                  <br />
                  <a href={`mailto:${email}`}>{email}</a>
                </>
              )}
            </p>
          </div>
        </div>
      </div>
    </>
  );
}
