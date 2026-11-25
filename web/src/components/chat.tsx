"use client";

import { useEffect, useRef, useState } from "react";

// Keyword answers from the prototype. To be replaced by a real assistant via the API.
const KB: [RegExp, string][] = [
  [/fee|price|cost|কত/, "Student is ৳500, Professional ৳2,000 and Life member ৳25,000 (one time)."],
  [/renew/, "Open the Member portal, then Membership, then Renew membership."],
  [/id|qr|card/, "Your QR digital ID is in the Member portal under Digital ID."],
  [/event|agm|meeting/, "The next event is the Annual general meeting on 12 Dec in Dhaka."],
  [/apply|join/, "Use Apply online: account, form, documents, eligibility, payment and review."],
];
const FALLBACK = "I can help with fees, renewal, digital ID, events and applications. Which one do you need?";

export function Chat() {
  const [open, setOpen] = useState(false);
  const [msgs, setMsgs] = useState<{ u: boolean; t: string }[]>([
    { u: false, t: "Hi! Ask about fees, renewal, your digital ID or events." },
  ]);
  const [v, setV] = useState("");
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [msgs]);

  return (
    <>
      <button id="fab" aria-label="Open AI assistant" onClick={() => setOpen((o) => !o)}>
        AI
      </button>
      <div id="chat" role="dialog" aria-label="AI assistant" className={open ? "open" : ""}>
        <div style={{ padding: 14, borderBottom: "1px solid var(--line)", fontWeight: 600 }}>Ask DCAB Assistant</div>
        <div id="msgs" ref={box}>
          {msgs.map((m, i) => (
            <div key={i} className={"m" + (m.u ? " u" : "")}>
              {m.t}
            </div>
          ))}
        </div>
        <form
          style={{ display: "flex", gap: 6, padding: 10, borderTop: "1px solid var(--line)" }}
          onSubmit={(e) => {
            e.preventDefault();
            const q = v.trim();
            if (!q) return;
            setMsgs((m) => [...m, { u: true, t: q }]);
            setV("");
            const r = (KB.find((k) => k[0].test(q.toLowerCase())) || [null, FALLBACK])[1];
            setTimeout(() => setMsgs((m) => [...m, { u: false, t: r }]), 450);
          }}
        >
          <input className="field" placeholder="Type a question" style={{ margin: 0 }} value={v} onChange={(e) => setV(e.target.value)} />
          <button className="btn">Send</button>
        </form>
      </div>
    </>
  );
}
