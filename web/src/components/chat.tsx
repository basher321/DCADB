"use client";

import { useEffect, useRef, useState } from "react";

import { api } from "@/lib/api";

// Answers come from the DCAB assistant (POST /v1/assistant/ask): keyword answers with live fees and
// events, and Claude for other questions when the super admin has turned it on.
const FALLBACK = "Sorry, the assistant is not available right now. Please use the Contact page.";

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
            api<{ answer: string }>("/v1/assistant/ask", { method: "POST", json: { question: q.slice(0, 500) } })
              .then((r) => setMsgs((m) => [...m, { u: false, t: r.answer }]))
              .catch((err) => setMsgs((m) => [...m, { u: false, t: err?.status === 429 ? err.message : FALLBACK }]));
          }}
        >
          <input className="field" placeholder="Type a question" style={{ margin: 0 }} value={v} onChange={(e) => setV(e.target.value)} />
          <button className="btn">Send</button>
        </form>
      </div>
    </>
  );
}
