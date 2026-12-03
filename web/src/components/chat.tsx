"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import { ApplyWizard } from "@/app/apply/wizard";
import { PayButton } from "@/components/actions";
import { type Io, type Mode, type Reply, STOP_WORDS, Stop, runApply, runStatus } from "@/components/chat-apply";
import { Messenger } from "@/components/messenger";
import { api } from "@/lib/api";

// BE-16 (specs/backend/16_assistant_agent.md): the DCAB assistant (POST /v1/assistant/ask) answers only from
// the database. Answers come as UI blocks (text, cards, buttons); an "apply" button opens the membership
// application inside the chat (the same flow as /apply: account, details, documents, eligibility, payment).
// BE-17 (specs/backend/17_chat.md): a second tab, Chats, where signed-in people message each other.
// BE-19 (specs/backend/19_agent_site_and_commands.md): website information too; a signed-in super admin's
// commands are carried out by the API with their own session, each change only after they press Confirm.
// specs/web/02_chat_apply.md: an "apply" button starts the application as a conversation (chat-apply.ts): the
// assistant asks one question at a time, takes answers and files, reports mismatches, submits and then tells
// the applicant the status. "Use the form instead" still opens the form above inside the chat.
const FALLBACK = "Sorry, the assistant is not available right now. Please use the Contact page.";
const GREETING = "Hi! Ask me anything about DCAB.";
/** "What is my application status?" and similar questions answer from the applicant's own application. */
const STATUS_QUESTION = /\b(my\s+application|application\s+status|status\s+of\s+(my\s+)?application|my\s+status)\b|আবেদনের\s*(অবস্থা|স্ট্যাটাস)/i;

export type Action = { label: string; kind: "link" | "ask" | "apply" | "form"; value: string };
type Card = { title: string; subtitle?: string | null; body?: string | null; image?: string | null; href?: string | null; badge?: string | null; action?: Action | null };
export type Block = {
  type: "text" | "cards" | "actions" | "confirm" | "data" | "pay";
  title?: string | null;
  text?: string | null;
  items?: Card[] | null;
  actions?: Action[] | null;
  code?: string | null;
  token?: string | null;
};
type Ask = { answer: string; topic: string | null; suggestions: string[]; blocks?: Block[] };
type Msg = { u: true; t: string } | { u: false; blocks: Block[]; suggestions?: string[] };

const textMsg = (t: string): Msg => ({ u: false, blocks: [{ type: "text", text: t }] });
const external = (href: string) => /^https?:\/\//.test(href);

function Href({ href, className, children }: { href: string; className?: string; children: React.ReactNode }) {
  return external(href) ? (
    <a href={href} className={className} target="_blank" rel="noopener noreferrer">
      {children}
    </a>
  ) : (
    <Link href={href} className={className}>
      {children}
    </Link>
  );
}

export function Chat() {
  const [open, setOpen] = useState(false);
  const panelRef = useRef<HTMLDivElement>(null);
  const fabRef = useRef<HTMLButtonElement>(null);
  // A click or tap anywhere outside the panel (and outside the AI button) closes it; what was typed stays.
  useEffect(() => {
    if (!open) return;
    const away = (e: PointerEvent) => {
      const t = e.target as Node | null;
      if (!t || !t.isConnected || panelRef.current?.contains(t) || fabRef.current?.contains(t)) return;
      setOpen(false);
    };
    document.addEventListener("pointerdown", away);
    return () => document.removeEventListener("pointerdown", away);
  }, [open]);
  const [tab, setTab] = useState<"ai" | "chats">("ai");
  const [unread, setUnread] = useState(0);
  const onUnread = useCallback((n: number) => setUnread(n), []);
  const [msgs, setMsgs] = useState<Msg[]>([{ u: false, blocks: [{ type: "text", text: GREETING }] }]);
  const [v, setV] = useState("");
  const [busy, setBusy] = useState(false);
  const [applying, setApplying] = useState<string | null>(null); // membership type code ("" = choose in the form)
  const [decided, setDecided] = useState<Record<string, "confirmed" | "cancelled">>({}); // confirm cards by token
  const box = useRef<HTMLDivElement>(null);
  const topic = useRef<string | null>(null); // the last answer's topic: a follow-up question continues it
  // The application conversation (chat-apply.ts): while it runs, typed answers, chips and files go to it.
  const [guide, setGuide] = useState(false);
  const [want, setWant] = useState<Mode | null>(null); // what the open question expects
  const pending = useRef<{ resolve: (r: Reply) => void; reject: (e: Error) => void; mode: Mode } | null>(null);
  const working = busy || (guide && want === null);

  useEffect(() => {
    if (box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [msgs, busy, want]);

  const blocksOf = (b: string | Block[]): Block[] => (typeof b === "string" ? [{ type: "text", text: b }] : b);
  const io: Io = {
    say: (b) => setMsgs((m) => [...m, { u: false, blocks: blocksOf(b) }]),
    ask: (b, o = {}) =>
      new Promise<Reply>((resolve, reject) => {
        setMsgs((m) => [...m, { u: false, blocks: blocksOf(b), suggestions: o.choices }]);
        pending.current = { resolve, reject, mode: o.mode || "text" };
        setWant(o.mode || "text");
      }),
  };

  // Hand the applicant's answer to the open question; "stop" ends the conversation.
  const answer = (text: string, file?: File): boolean => {
    const p = pending.current;
    if (!p) return false;
    pending.current = null;
    setWant(null);
    setV("");
    const shown = p.mode === "password" ? "•".repeat(Math.min(Math.max(text.length, 6), 12)) : file ? `📎 ${file.name}` : text;
    setMsgs((m) => [...m, { u: true, t: shown }]);
    if (STOP_WORDS.test(text.trim())) p.reject(new Stop());
    else p.resolve({ text, file });
    return true;
  };

  const startGuide = (run: (io: Io) => Promise<void>) => {
    if (guide) return;
    setGuide(true);
    run(io)
      .catch((e) =>
        io.say(
          e instanceof Stop
            ? "OK, I stopped. Anything you saved stays as a draft. Tap Apply any time to continue."
            : `Sorry, something went wrong: ${e instanceof Error ? e.message : "please try again"}. Your saved answers are kept.`,
        ),
      )
      .finally(() => {
        pending.current = null;
        setWant(null);
        setGuide(false);
      });
  };

  const stopGuide = () => {
    const p = pending.current;
    pending.current = null;
    setWant(null);
    p?.reject(new Stop());
  };

  const ask = (raw: string) => {
    if (pending.current) {
      if (pending.current.mode === "password" ? raw : raw.trim()) answer(pending.current.mode === "password" ? raw : raw.trim().slice(0, 500));
      return;
    }
    const q = raw.trim().slice(0, 500);
    if (!q || busy || guide) return;
    if (STATUS_QUESTION.test(q)) {
      setMsgs((m) => [...m, { u: true, t: q }]);
      setV("");
      return startGuide(runStatus);
    }
    setMsgs((m) => [...m, { u: true, t: q }]);
    setV("");
    setBusy(true);
    api<Ask>("/v1/assistant/ask", { method: "POST", json: { question: q, previous_topic: topic.current } })
      .then((r) => {
        if (r.topic) topic.current = r.topic;
        setMsgs((m) => [...m, { u: false, blocks: r.blocks?.length ? r.blocks : [{ type: "text", text: r.answer }], suggestions: r.suggestions }]);
      })
      .catch((err) => setMsgs((m) => [...m, textMsg(err?.status === 429 ? err.message : FALLBACK)]))
      .finally(() => setBusy(false));
  };

  // BE-19: the super admin confirms (or cancels) one change the agent proposed
  const decide = (token: string, ok: boolean) => {
    if (busy || decided[token]) return;
    setDecided((d) => ({ ...d, [token]: ok ? "confirmed" : "cancelled" }));
    if (!ok) return setMsgs((m) => [...m, textMsg("Cancelled. Nothing was changed.")]);
    setBusy(true);
    api<Ask>("/v1/assistant/command/confirm", { method: "POST", json: { token } })
      .then((r) => setMsgs((m) => [...m, { u: false, blocks: r.blocks?.length ? r.blocks : [{ type: "text", text: r.answer }] }]))
      .catch((err) => setMsgs((m) => [...m, textMsg(err instanceof Error ? err.message : FALLBACK)]))
      .finally(() => setBusy(false));
  };

  const act = (a: Action) => {
    if (a.kind === "ask") return ask(a.value);
    if (a.kind === "form") {
      stopGuide();
      return setApplying(a.value);
    }
    if (a.kind === "apply") {
      if (guide) return;
      setMsgs((m) => [
        ...m,
        { u: true, t: a.label },
        { u: false, blocks: [{ type: "actions", actions: [{ label: "Use the form instead", kind: "form", value: a.value }] }] },
      ]);
      return startGuide((io) => runApply(io, a.value));
    }
  };

  const button = (a: Action, i: number, cls = "chip") =>
    a.kind === "link" ? (
      <Href key={i} href={a.value} className={cls}>
        {a.label}
      </Href>
    ) : (
      <button key={i} type="button" className={cls + (a.kind === "apply" ? " on" : "")} disabled={a.kind === "form" ? false : working || (guide && a.kind === "apply")} onClick={() => act(a)}>
        {a.label}
      </button>
    );

  const block = (b: Block, i: number) => {
    if (b.type === "text")
      return b.text ? (
        <p key={i}>
          {b.title && <b className="cagent">{b.title}: </b>}
          {b.text}
        </p>
      ) : null;
    if (b.type === "pay")
      return b.token ? (
        <div key={i} className="cacts">
          {b.text && <small className="mute">{b.text}</small>}
          <PayButton invoiceId={b.token} label="Pay now" className="mini ok" />
        </div>
      ) : null;
    if (b.type === "data")
      return (
        <details key={i} className="cdata">
          <summary>{b.title || "Result"}</summary>
          <pre>{b.code}</pre>
        </details>
      );
    if (b.type === "confirm") {
      const state = b.token ? decided[b.token] : "cancelled";
      return (
        <div key={i} className="cconfirm">
          <b>{b.title}</b>
          <code>{b.text}</code>
          {b.code && b.code !== "{}" && <pre>{b.code}</pre>}
          {state ? (
            <small className="mute">{state === "confirmed" ? "Confirmed." : "Cancelled."}</small>
          ) : (
            <div className="cacts">
              <button type="button" className="mini ok" disabled={busy} onClick={() => decide(b.token!, true)}>
                Confirm
              </button>
              <button type="button" className="mini no" disabled={busy} onClick={() => decide(b.token!, false)}>
                Cancel
              </button>
            </div>
          )}
        </div>
      );
    }
    if (b.type === "actions") return <div key={i} className="cacts">{(b.actions || []).map((a, j) => button(a, j))}</div>;
    return (
      <div key={i}>
        {b.title && <div className="ctitle">{b.title}</div>}
        <div className="ccards">
          {(b.items || []).map((c, j) => {
            const inner = (
              <>
                {c.image && (
                  // eslint-disable-next-line @next/next/no-img-element -- API-hosted pictures of any size
                  <img src={c.image} alt="" loading="lazy" />
                )}
                <span>
                  <b>{c.title}</b>
                  {c.badge && <span className="tag">{c.badge}</span>}
                  {c.subtitle && <small>{c.subtitle}</small>}
                  {c.body && <small className="mute">{c.body}</small>}
                </span>
              </>
            );
            return (
              <div key={j} className="ccard">
                {c.href ? <Href href={c.href} className="cbody">{inner}</Href> : <div className="cbody">{inner}</div>}
                {c.action && button(c.action, 0, "mini ok")}
              </div>
            );
          })}
        </div>
      </div>
    );
  };

  return (
    <>
      <button id="fab" ref={fabRef} aria-label={unread ? `Open chat, ${unread} unread` : "Open AI assistant and chats"} onClick={() => setOpen((o) => !o)}>
        AI
        {unread > 0 && <span className="fab-badge">{unread > 99 ? "99+" : unread}</span>}
      </button>
      <div id="chat" ref={panelRef} role="dialog" aria-label={tab === "chats" ? "Chats" : "AI assistant"} className={(open ? "open" : "") + (applying !== null && tab === "ai" ? " wide" : "") + (tab === "chats" ? " chats" : "")}>
        <div className="chead">
          {applying !== null && tab === "ai" ? (
            <span>Apply for membership</span>
          ) : (
            <span className="ctabs" role="tablist">
              <button type="button" role="tab" aria-selected={tab === "ai"} className={tab === "ai" ? "on" : ""} onClick={() => setTab("ai")}>
                AI assistant
              </button>
              <button type="button" role="tab" aria-selected={tab === "chats"} className={tab === "chats" ? "on" : ""} onClick={() => setTab("chats")}>
                Chats
                {unread > 0 && <span className="ctab-badge">{unread > 99 ? "99+" : unread}</span>}
              </button>
            </span>
          )}
          {applying !== null && tab === "ai" ? (
            <button type="button" className="mini" onClick={() => setApplying(null)}>
              Back to chat
            </button>
          ) : (
            <button type="button" className="mini" aria-label="Close" onClick={() => setOpen(false)}>
              ✕
            </button>
          )}
        </div>
        <div className="ctab-chats" hidden={tab !== "chats"}>
          <Messenger active={open && tab === "chats"} onUnread={onUnread} />
        </div>
        {tab !== "ai" ? null : applying !== null ? (
          <div id="chatapply">
            <ApplyWizard key={applying} category={applying} />
            <p className="mute" style={{ fontSize: 13, marginTop: 8 }}>
              Paid types: use Pay now on the Payment step; your application goes to review once the payment is confirmed. Free types go
              straight to review. You get an email when an admin approves you.
            </p>
          </div>
        ) : (
          <>
            <div id="msgs" ref={box} aria-live="polite">
              {msgs.map((m, i) =>
                m.u ? (
                  <div key={i} className="m u">
                    {m.t}
                  </div>
                ) : (
                  <div key={i} className="m bot">
                    {m.blocks.map(block)}
                    {i === msgs.length - 1 && !!m.suggestions?.length && (
                      <div className="cacts">{m.suggestions.map((s, j) => button({ label: s, kind: "ask", value: s }, j))}</div>
                    )}
                  </div>
                ),
              )}
              {working && <div className="m bot mute">{guide ? "Checking…" : "Looking it up…"}</div>}
            </div>
            <form
              style={{ display: "flex", gap: 6, padding: 10, borderTop: "1px solid var(--line)" }}
              onSubmit={(e) => {
                e.preventDefault();
                ask(v);
              }}
            >
              {want === "file" && (
                <label className="btn ghost" style={{ margin: 0, padding: "0 12px", display: "grid", placeItems: "center" }} title="Choose a file (PDF or picture, up to 5 MB)">
                  📎
                  <input
                    type="file"
                    accept="application/pdf,image/*"
                    hidden
                    aria-label="Choose a file"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      e.target.value = "";
                      if (f) answer(f.name, f);
                    }}
                  />
                </label>
              )}
              <input
                className="field"
                type={want === "password" ? "password" : "text"}
                autoComplete={want === "password" ? "current-password" : "off"}
                placeholder={want === "file" ? "Tap 📎 to choose the file" : want ? "Type your answer" : "Type a question"}
                aria-label={want ? "Your answer" : "Your question"}
                style={{ margin: 0 }}
                maxLength={want === "password" ? 128 : 500}
                value={v}
                onChange={(e) => setV(e.target.value)}
              />
              <button className="btn" disabled={working}>
                Send
              </button>
            </form>
          </>
        )}
      </div>
    </>
  );
}
