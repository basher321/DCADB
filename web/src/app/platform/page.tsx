import type { Metadata } from "next";
import Link from "next/link";
import { PageHead } from "@/components/sections";
import { ToastButton } from "@/components/toast";

export const metadata: Metadata = { title: "Online services" };

const SERVICES = [
  ["📝", "Apply for membership", "Fill in the form, upload documents and pay securely online.", "Apply now", "/apply"],
  ["🪪", "Digital QR ID", "Get a verified QR ID card as soon as your application is approved.", "Open portal", "/member"],
  ["💳", "Dues and payments", "Pay membership fees and renewals securely and download receipts.", "Open portal", "/member"],
  ["📅", "Event registration", "Register for meetings, workshops and conferences in a few taps.", "See events", "/events"],
  ["📜", "Certificates", "Download your membership and training certificates anytime.", "Open portal", "/member"],
  ["📇", "Member directory", "Search verified members by name, city or profession.", "Search", "/directory"],
];

export default function Platform() {
  return (
    <>
      <PageHead title="Online services" sub="Everything you need from the association, available online at any time." />
      <div className="grid g3">
        {SERVICES.map((c) => (
          <div className="pt-c" key={c[1]}>
            <div className="pt-i">{c[0]}</div>
            <h3>{c[1]}</h3>
            <p style={{ marginTop: 8 }}>{c[2]}</p>
            <Link className="pt-b" href={c[4]}>
              {c[3]} →
            </Link>
          </div>
        ))}
      </div>
      <div className="sec">
        <h2>Mobile experience</h2>
        <div className="card">
          Installable app with offline ID, push notifications and a mobile dashboard.
          <br />
          <ToastButton msg="Add to home screen from your browser menu" className="btn g" style={{ marginTop: 14 }}>
            Install the app
          </ToastButton>
        </div>
      </div>
    </>
  );
}
