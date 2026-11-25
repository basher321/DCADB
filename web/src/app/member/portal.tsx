"use client";

import { useState } from "react";
import { IdCard } from "@/components/id-card";
import { EventGrid } from "@/components/sections";
import { ToastButton } from "@/components/toast";
import { EVENTS } from "@/lib/data";

const TABS = ["Overview", "My profile", "Membership", "Digital ID", "Finance", "Events", "Certificates", "Notifications"];
const PAY = [
  ["Annual renewal", "12 Nov 2026", "৳0"],
  ["Workshop fee", "03 Aug 2026", "৳0"],
  ["Annual renewal", "12 Nov 2025", "৳0"],
];

const Cards = ({ items }: { items: React.ReactNode[] }) => (
  <div className="grid g3">
    {items.map((x, i) => (
      <div className="card" key={i}>
        {x}
      </div>
    ))}
  </div>
);

function Overview() {
  const C = 276,
    d = 312;
  return (
    <>
      <h2>Welcome back, Tahmina</h2>
      <p className="mute" style={{ marginBottom: 16 }}>
        Your membership is active.
      </p>
      <Cards
        items={[
          <div key="d" style={{ display: "flex", gap: 16, alignItems: "center" }}>
            <svg width="104" height="104" viewBox="0 0 110 110" aria-hidden="true">
              <circle cx="55" cy="55" r="44" fill="none" stroke="var(--s2)" strokeWidth="10" />
              <circle cx="55" cy="55" r="44" fill="none" stroke="var(--g)" strokeWidth="10" strokeLinecap="round" strokeDasharray={`${(C * d) / 365} ${C}`} transform="rotate(-90 55 55)" />
            </svg>
            <div>
              <div className="num">{d}</div>
              <span className="mute">days left</span>
            </div>
          </div>,
          <>
            <span className="mute">Next event</span>
            <h3 style={{ marginTop: 6 }}>Annual general meeting</h3>
            <span className="mute">12 Dec · Dhaka</span>
          </>,
          <>
            <span className="mute">Unread notifications</span>
            <div className="num">3</div>
          </>,
        ]}
      />
    </>
  );
}

const PANELS: (() => React.ReactNode)[] = [
  Overview,
  () => (
    <>
      <h2>My profile</h2>
      <div className="card" style={{ marginTop: 14 }}>
        <input className="field" defaultValue="Tahmina Akter" aria-label="Name" />
        <input className="field" defaultValue="BSc Architecture, BUET" aria-label="Education" />
        <input className="field" defaultValue="Senior architect, 9 years" aria-label="Experience" />
        <ToastButton msg="Profile saved" className="btn g" style={{ marginTop: 8 }}>
          Save changes
        </ToastButton>
      </div>
    </>
  ),
  () => (
    <>
      <h2>Membership</h2>
      <Cards
        items={[
          <>
            <span className="tag">Active</span>
            <h3 style={{ margin: "10px 0 2px" }}>Professional</h3>
            <p className="mute">Expires 31 Dec 2027</p>
          </>,
          <>
            <b>Renew early</b>
            <p className="mute" style={{ margin: "6px 0 12px" }}>
              Add one year for ৳2,000.
            </p>
            <ToastButton msg="Renewal started" className="btn g">
              Renew membership
            </ToastButton>
          </>,
          <>
            <b>Move up</b>
            <p className="mute" style={{ margin: "6px 0 12px" }}>
              Become a life member and vote.
            </p>
            <ToastButton msg="Upgrade request sent" className="btn ghost">
              Request upgrade
            </ToastButton>
          </>,
        ]}
      />
    </>
  ),
  () => (
    <>
      <h2>Digital ID</h2>
      <div className="grid g2" style={{ marginTop: 14 }}>
        <IdCard big />
        <div className="card">
          <p className="mute">Anyone can scan this code to confirm that your membership is valid. Public verification needs no login.</p>
          <ToastButton msg="ID downloaded" className="btn g" style={{ margin: "14px 8px 0 0" }}>
            Download ID
          </ToastButton>
          <ToastButton msg="Verification link copied" className="btn ghost" style={{ marginTop: 14 }}>
            Copy verification link
          </ToastButton>
        </div>
      </div>
    </>
  ),
  () => (
    <>
      <h2>Finance</h2>
      <div className="card" style={{ marginTop: 14 }}>
        <table>
          <thead>
            <tr>
              <th>Item</th>
              <th>Date</th>
              <th>Amount</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {PAY.map((p, i) => (
              <tr key={i}>
                <td>{p[0]}</td>
                <td>{p[1]}</td>
                <td>{p[2]}</td>
                <td>
                  <ToastButton msg="Receipt downloaded">Receipt</ToastButton>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  ),
  () => (
    <>
      <h2>Events</h2>
      <div style={{ marginTop: 14 }}>
        <EventGrid events={EVENTS.slice(0, 2)} cols="g2" />
        <p className="mute" style={{ marginTop: 12 }}>
          Registration history: 6 events attended.
        </p>
      </div>
    </>
  ),
  () => (
    <>
      <h2>Certificates</h2>
      <div className="card" style={{ marginTop: 14 }}>
        <b>Membership certificate 2026</b>
        <p className="mute" style={{ margin: "4px 0 12px" }}>
          Issued 12 Nov 2026
        </p>
        <ToastButton msg="Certificate downloaded" className="btn g">
          Download PDF
        </ToastButton>
      </div>
    </>
  ),
  () => (
    <>
      <h2>Notifications</h2>
      <div className="card" style={{ marginTop: 14 }}>
        {["Renewal opens for 2027", "Payment received. Receipt ready", "AGM registration confirmed"].map((n) => (
          <div key={n} style={{ padding: "12px 0", borderBottom: "1px solid var(--line)" }}>
            {n}
          </div>
        ))}
      </div>
    </>
  ),
];

export function MemberPortal() {
  const [tab, setTab] = useState(0);
  const Panel = PANELS[tab];
  return (
    <div className="layout">
      <div className="side">
        {TABS.map((t, i) => (
          <a
            key={t}
            href="#"
            className={i === tab ? "cur" : ""}
            onClick={(e) => {
              e.preventDefault();
              setTab(i);
            }}
          >
            {t}
          </a>
        ))}
      </div>
      <div>
        <Panel />
      </div>
    </div>
  );
}
