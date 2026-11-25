import type { Metadata } from "next";
import { PageHead } from "@/components/sections";
import { ToastButton } from "@/components/toast";

export const metadata: Metadata = { title: "Contact" };

export default function Contact() {
  return (
    <>
      <PageHead title="Contact" sub="Offices, map and a direct message form." logo />
      <div className="grid g2">
        <div className="card">
          <input className="field" placeholder="Your name" aria-label="Your name" />
          <input className="field" placeholder="Email address" aria-label="Email address" />
          <textarea className="field" rows={4} placeholder="How can we help?" aria-label="Message" />
          <ToastButton msg="Message sent" className="btn g" style={{ marginTop: 8 }}>
            Send message
          </ToastButton>
        </div>
        <div>
          <div className="map">Map of head office</div>
          <div className="card sm" style={{ marginTop: 16 }}>
            <b>Head office</b>
            <p className="mute">
              House 12, Road 5, Dhanmondi, Dhaka
              <br />
              +880 2 5555 0100 · Sat–Thu, 9am–5pm
            </p>
          </div>
        </div>
      </div>
    </>
  );
}
