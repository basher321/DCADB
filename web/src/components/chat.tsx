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
// BE-23 (specs/backend/23_chat_whatsapp_ai.md): English / Bangla switch, suggested questions on the greeting,
// minimize and close, AI-written answers (lang is sent), and WhatsApp support numbers for members and staff.
type Lang = "en" | "bn";
const T = {
  en: {
    greeting: "Hi! Ask me anything about DCAB.",
    suggest: ["Membership fees", "How to apply", "Upcoming events", "Leadership", "Contact"],
    fallback: "Sorry, the assistant is not available right now. Please use the Contact page.",
    placeholder: "Type a question",
    send: "Send",
    looking: "Looking it up…",
    whatsapp: "WhatsApp support",
    waPick: "Chat with DCAB on WhatsApp:",
    other: "বাংলা",
    otherLabel: "Switch to Bangla",
    minimize: "Minimize",
    close: "Close",
  },
  bn: {
    greeting: "আসসালামু আলাইকুম! DCAB সম্পর্কে যেকোনো প্রশ্ন করুন।",
    suggest: ["সদস্য ফি কত", "আবেদন কীভাবে করব", "ইভেন্ট", "নেতৃত্ব", "যোগাযোগের ঠিকানা"],
    fallback: "দুঃখিত, এখন সহকারী পাওয়া যাচ্ছে না। অনুগ্রহ করে যোগাযোগ পাতা ব্যবহার করুন।",
    placeholder: "আপনার প্রশ্ন লিখুন",
    send: "পাঠান",
    looking: "খোঁজা হচ্ছে…",
    whatsapp: "হোয়াটসঅ্যাপ সাপোর্ট",
    waPick: "হোয়াটসঅ্যাপে DCAB-এর সাথে কথা বলুন:",
    other: "EN",
    otherLabel: "Switch to English",
    minimize: "ছোট করুন",
    close: "বন্ধ করুন",
  },
} as const;
type WhatsApp = { numbers: { label: string; number: string; link: string }[]; text: string };
const greet = (lang: Lang): Msg => ({ u: false, blocks: [{ type: "text", text: T[lang].greeting }], suggestions: [...T[lang].suggest] });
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
  const [lang, setLang] = useState<Lang>("en");
  const t = T[lang];
  const [msgs, setMsgs] = useState<Msg[]>([greet("en")]);
  const [wa, setWa] = useState<WhatsApp | null>(null); // BE-23: members and staff only (empty for others)
  const [waOpen, setWaOpen] = useState(false);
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
  }, [msgs, busy, want, waOpen]);

  // BE-23: the chosen language is kept on this device; a greeting not yet answered follows it
  useEffect(() => {
    const saved = window.localStorage.getItem("dcab.chat.lang");
    if (saved === "bn") switchLang("bn");
  }, []);
  const switchLang = (l: Lang) => {
    setLang(l);
    window.localStorage.setItem("dcab.chat.lang", l);
    setMsgs((m) => (m.length === 1 && !m[0].u ? [greet(l)] : m));
  };
  // BE-23: WhatsApp numbers when the panel opens (the API gives them only to members and staff)
  useEffect(() => {
    if (!open) return;
    api<WhatsApp>(`/v1/assistant/whatsapp?lang=${lang}`)
      .then(setWa)
      .catch(() => setWa(null));
  }, [open, lang]);
  // On a computer the wa.me page hands the ready text to WhatsApp Web a second time (the text shows twice),
  // so computers open WhatsApp Web directly; phones keep wa.me, which opens the WhatsApp app.
  const waHref = (n: WhatsApp["numbers"][number]) =>
    /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent)
      ? n.link
      : `https://web.whatsapp.com/send?phone=${n.number}&text=${encodeURIComponent(wa?.text || "")}`;
  // the number itself is shown on the button: 8801767279479 -> +880 1767-279479
  const waShow = (d: string) => (/^8801\d{9}$/.test(d) ? `+880 ${d.slice(3, 7)}-${d.slice(7)}` : `+${d}`);
  const waActions = (): Action[] =>
    (wa?.numbers || []).map((n) => ({ label: `${n.label} · ${waShow(n.number)}`, kind: "link", value: waHref(n) }));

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
    api<Ask>("/v1/assistant/ask", { method: "POST", json: { question: q, previous_topic: topic.current, lang } })
      .then((r) => {
        if (r.topic) topic.current = r.topic;
        const blocks: Block[] = r.blocks?.length ? r.blocks : [{ type: "text", text: r.answer }];
        // BE-23: no answer -> members and staff are offered WhatsApp support
        if (!r.topic && waActions().length) blocks.push({ type: "actions", actions: waActions() });
        setMsgs((m) => [...m, { u: false, blocks, suggestions: r.suggestions }]);
      })
      .catch((err) => setMsgs((m) => [...m, textMsg(err?.status === 429 ? err.message : t.fallback)]))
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
      .catch((err) => setMsgs((m) => [...m, textMsg(err instanceof Error ? err.message : t.fallback)]))
      .finally(() => setBusy(false));
  };

  // BE-23: minimize keeps the conversation; close also starts a new one (not while an application runs)
  const close = () => {
    setOpen(false);
    setWaOpen(false);
    if (guide || applying !== null || busy) return;
    setMsgs([greet(lang)]);
    setDecided({});
    topic.current = null;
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
            <span className="cbtns">
              {tab === "ai" && (
                <button type="button" className="mini clang" aria-label={t.otherLabel} title={t.otherLabel} onClick={() => switchLang(lang === "en" ? "bn" : "en")}>
                  {t.other}
                </button>
              )}
              <button type="button" className="mini" aria-label={t.minimize} title={t.minimize} onClick={() => setOpen(false)}>
                –
              </button>
              <button type="button" className="mini" aria-label={t.close} title={t.close} onClick={close}>
                ✕
              </button>
            </span>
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
              {working && <div className="m bot mute">{guide ? "Checking…" : t.looking}</div>}
              {waOpen && !!wa?.numbers.length && (
                <div className="m bot">
                  <p>{t.waPick}</p>
                  <div className="cacts">{waActions().map((a, j) => button(a, j, "chip cwa"))}</div>
                </div>
              )}
            </div>
            {!!wa?.numbers.length && !guide && (
              <div className="cwabar">
                <button type="button" className="chip cwa" aria-expanded={waOpen} onClick={() => setWaOpen((o) => !o)}>
                  <svg viewBox="0 0 24 24" width="15" height="15" aria-hidden="true" fill="currentColor">
                    <path d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2Zm0 18.2a8.2 8.2 0 0 1-4.2-1.1l-.3-.2-3 .8.8-2.9-.2-.3A8.2 8.2 0 1 1 12 20.2Zm4.5-6.1c-.2-.1-1.5-.7-1.7-.8s-.4-.1-.6.1l-.8 1c-.1.2-.3.2-.5.1a6.7 6.7 0 0 1-3.3-2.9c-.2-.4.2-.4.7-1.3.1-.2 0-.3 0-.4l-.8-1.8c-.2-.5-.4-.4-.6-.4h-.5a1 1 0 0 0-.7.3 3 3 0 0 0-.9 2.2 5.2 5.2 0 0 0 1.1 2.8 11.9 11.9 0 0 0 4.6 4c1.7.7 2.4.8 3.2.7.5-.1 1.5-.6 1.8-1.2s.2-1.1.1-1.2-.2-.2-.4-.3Z" />
                  </svg>
                  {t.whatsapp}
                </button>
              </div>
            )}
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
                placeholder={want === "file" ? "Tap 📎 to choose the file" : want ? "Type your answer" : t.placeholder}
                aria-label={want ? "Your answer" : "Your question"}
                style={{ margin: 0 }}
                maxLength={want === "password" ? 128 : 500}
                value={v}
                onChange={(e) => setV(e.target.value)}
              />
              <button className="btn" disabled={working}>
                {t.send}
              </button>
            </form>
          </>
        )}
      </div>
    </>
  );
}
