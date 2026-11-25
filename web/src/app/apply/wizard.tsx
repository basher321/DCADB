"use client";

import { useState } from "react";
import { toast } from "@/components/toast";
import { PLANS } from "@/lib/data";
import { demo, useDemo } from "@/lib/demo-store";

const STEPS = ["Create account", "Application form", "Upload documents", "Eligibility check", "Payment", "Review"];

export function ApplyWizard() {
  const { plan } = useDemo();
  const [st, setSt] = useState(0);
  const [eligible, setEligible] = useState(false);
  const [checking, setChecking] = useState(false);
  const [memId, setMemId] = useState("");
  const [ap, setAp] = useState({ name: "", prof: "", city: "" });
  const p = PLANS[plan];

  const next = () => {
    if (st === 3 && !eligible) {
      setChecking(true);
      setTimeout(() => {
        setChecking(false);
        setEligible(true);
      }, 800);
      return;
    }
    if (st === 5) {
      if (memId) {
        setSt(0);
        setEligible(false);
        setMemId("");
        setAp({ name: "", prof: "", city: "" });
        return;
      }
      if (!ap.name.trim()) {
        setSt(1);
        toast("Please enter your full name");
        return;
      }
      const id = "NA-2026-" + (480 + Math.floor(Math.random() * 90));
      setMemId(id);
      demo.submit({
        name: ap.name.trim(),
        plan: p.name,
        docs: "3 of 3 documents",
        payment: "Payment received",
        profession: ap.prof.trim() || "—",
        city: ap.city.trim() || "—",
      });
      toast("Application submitted. Waiting for admin approval");
      return;
    }
    setSt(st + 1);
  };

  const body = [
    <>
      <input className="field" placeholder="Email address" aria-label="Email address" />
      <input className="field" type="password" placeholder="Create password" aria-label="Create password" />
    </>,
    <>
      <label className="mute" htmlFor="apc">
        Membership category
      </label>
      <select className="field" id="apc" value={plan} onChange={(e) => demo.set({ plan: +e.target.value })}>
        {PLANS.map((x, i) => (
          <option key={x.name} value={i}>
            {x.name} · {x.fee}
          </option>
        ))}
      </select>
      <input className="field" placeholder="Full name" aria-label="Full name" value={ap.name} onChange={(e) => setAp({ ...ap, name: e.target.value })} />
      <input className="field" placeholder="Profession or institution" aria-label="Profession or institution" value={ap.prof} onChange={(e) => setAp({ ...ap, prof: e.target.value })} />
      <input className="field" placeholder="City" aria-label="City" value={ap.city} onChange={(e) => setAp({ ...ap, city: e.target.value })} />
      <p className="mute">{p.who}. Your profile will be shown on the website only after admin approval.</p>
    </>,
    <div className="drop">
      Drop your ID and certificates here
      <br />
      <small>PDF, JPG or PNG · up to 5 MB each</small>
    </div>,
    <p>
      {eligible ? (
        <>
          <span className="tag">Eligible</span> Your documents match. Continue to payment.
        </>
      ) : (
        `We check your documents against the ${p.name} criteria.`
      )}
    </p>,
    <>
      <p className="mute">Amount due</p>
      <div className="num">{p.fee}</div>
      <p className="mute">bKash, Nagad or card</p>
    </>,
    memId ? (
      <p>
        <span className="tag w">Pending approval</span> Member ID <b>{memId}</b> is reserved. Your profile will not appear on the website until an admin approves it (within 2 working days).
      </p>
    ) : (
      <p className="mute">Confirm your details. After admin approval we generate your member ID and QR digital ID.</p>
    ),
  ];

  const label = checking ? "Checking…" : st === 5 ? (memId ? "Start over" : "Submit application") : st === 3 && !eligible ? "Run check" : "Continue";

  return (
    <div className="card">
      <div className="steps">
        {STEPS.map((s, i) => (
          <span key={s} className={i === st ? "on" : i < st ? "done" : ""}>
            {i < st ? "✓ " : ""}
            {s}
          </span>
        ))}
      </div>
      <div style={{ minHeight: 140 }}>{body[st]}</div>
      <div style={{ marginTop: 18, display: "flex", gap: 8 }}>
        <button type="button" className="btn ghost" style={{ visibility: st ? "visible" : "hidden" }} onClick={() => setSt(st - 1)}>
          Back
        </button>
        <button type="button" className="btn g" onClick={next} disabled={checking}>
          {label}
        </button>
      </div>
    </div>
  );
}
