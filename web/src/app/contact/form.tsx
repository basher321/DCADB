"use client";

import { useState } from "react";
import { api } from "@/lib/api";

export function ContactForm() {
  const [f, setF] = useState({ name: "", email: "", phone: "", subject: "", message: "", website: "" });
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState("");
  const [error, setError] = useState("");
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value });
  return (
    <form
      className="card"
      onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        setError("");
        try {
          const r = await api<{ message: string }>("/v1/contact", {
            method: "POST",
            json: { ...f, phone: f.phone || null, subject: f.subject || null, website: f.website || null },
          });
          setDone(r.message);
          setF({ name: "", email: "", phone: "", subject: "", message: "", website: "" });
        } catch (err) {
          setError(err instanceof Error ? err.message : "Could not send your message.");
        } finally {
          setBusy(false);
        }
      }}
    >
      <input className="field" placeholder="Your name" aria-label="Your name" required minLength={2} value={f.name} onChange={set("name")} />
      <input className="field" type="email" placeholder="Email address" aria-label="Email address" required value={f.email} onChange={set("email")} />
      <input className="field" placeholder="Phone (optional)" aria-label="Phone" value={f.phone} onChange={set("phone")} />
      <input className="field" placeholder="Subject (optional)" aria-label="Subject" value={f.subject} onChange={set("subject")} />
      <textarea className="field" rows={4} placeholder="How can we help?" aria-label="Message" required minLength={2} value={f.message} onChange={set("message")} />
      {/* Hidden from people; automated spam fills it in. */}
      <input type="text" name="website" tabIndex={-1} autoComplete="off" aria-hidden="true" value={f.website} onChange={set("website")} style={{ position: "absolute", left: -9999, width: 1, height: 1 }} />
      <button type="submit" className="btn g" style={{ marginTop: 8 }} disabled={busy}>
        {busy ? "Sending…" : "Send message"}
      </button>
      {done && (
        <p role="status" style={{ color: "var(--g)", marginTop: 10 }}>
          {done}
        </p>
      )}
      {error && (
        <p role="alert" className="err" style={{ marginTop: 10 }}>
          {error}
        </p>
      )}
    </form>
  );
}
