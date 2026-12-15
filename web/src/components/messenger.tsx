"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { API_URL, ApiError, api, getMe, type Me } from "@/lib/api";

// BE-17 (specs/backend/17_chat.md): people in the database chat with each other: direct chats and groups, files,
// voice notes, replies, forwards, edits, deletes for everyone, reactions, ticks, typing and online status.
// The host has no websockets, so this polls: the open chat every 3 s, the list every 6 s, the badge every 30 s.

type Person = { id: string; name: string; badge: string | null; subtitle: string | null; photo_url: string | null; online: boolean; last_seen_at: string | null; blocked: boolean };
type Last = { id: string; sender_name: string; mine: boolean; kind: string; preview: string; created_at: string; status: Status | null };
type Status = "sent" | "delivered" | "read";
type ChatS = {
  id: string; kind: "direct" | "group"; title: string; photo_url: string | null; other_user_id: string | null; online: boolean;
  last_seen_at: string | null; typing: string[]; last_message: Last | null; unread: number; pinned: boolean; archived: boolean;
  muted: boolean; role: "admin" | "member"; active: boolean; blocked: boolean; created_at: string;
};
type Att = { id: string; kind: "image" | "video" | "audio" | "voice" | "document"; content_type: string; file_name: string; size_bytes: number; width: number | null; height: number | null; url: string };
type Msg = {
  id: string; chat_id: string; sender_id: string; sender_name: string; mine: boolean; kind: "text" | "attachment" | "system";
  body: string | null; attachment: Att | null; reply_to: { id: string; sender_name: string; kind: string; preview: string } | null;
  forwarded: boolean; edited: boolean; deleted: boolean; reactions: { emoji: string; count: number; mine: boolean }[];
  status: Status | null; created_at: string; updated_at: string; pending?: boolean;
};
type Receipt = { user_id: string; joined_at: string; delivered_at: string | null; last_read_at: string | null };
type Page = { items: Msg[]; receipts: Receipt[]; typing: string[]; next_since: string; next_cursor: string | null };
type Detail = { chat: ChatS; participants: { person: Person; role: "admin" | "member"; joined_at: string }[] };
type View = "list" | "chat" | "new" | "group" | "info" | "forward";

const REACTIONS = ["👍", "❤️", "😂", "😮", "😢", "🙏", "🎉", "🔥"];
const EMOJI = "😀 😁 😂 🤣 😊 😍 😘 😎 🤔 😅 😇 🙂 😉 😢 😭 😡 👍 👎 👏 🙏 💪 🤝 👋 ❤️ 💯 🔥 🎉 ✅ ❌ ⭐ 📎 📷 📄 💡 ⏰ 📞".split(" ");
const DAY = new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Dhaka", day: "numeric", month: "short", year: "numeric" });
const TIME = new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Dhaka", hour: "numeric", minute: "2-digit", hour12: true });
const dayKey = (iso: string) => DAY.format(new Date(iso));

function dayLabel(iso: string) {
  const k = dayKey(iso);
  if (k === dayKey(new Date().toISOString())) return "Today";
  if (k === dayKey(new Date(Date.now() - 864e5).toISOString())) return "Yesterday";
  return k;
}
function shortTime(iso: string) {
  const k = dayKey(iso);
  return k === dayKey(new Date().toISOString()) ? TIME.format(new Date(iso)) : dayLabel(iso);
}
function seen(p: { online: boolean; last_seen_at: string | null }) {
  if (p.online) return "online";
  return p.last_seen_at ? `last seen ${dayLabel(p.last_seen_at).toLowerCase()} at ${TIME.format(new Date(p.last_seen_at))}` : "";
}
const size = (n: number) => (n < 1024 ? `${n} B` : n < 1048576 ? `${(n / 1024).toFixed(0)} KB` : `${(n / 1048576).toFixed(1)} MB`);
const initials = (s: string) => s.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join("").toUpperCase() || "?";
const hue = (s: string) => [...s].reduce((h, c) => (h * 31 + c.charCodeAt(0)) % 360, 7);
const sortMsgs = (a: Msg, b: Msg) => (a.created_at < b.created_at ? -1 : a.created_at > b.created_at ? 1 : a.id < b.id ? -1 : 1);
const errText = (e: unknown) => (e instanceof ApiError ? e.message : "Something went wrong. Please try again.");

function statusOf(m: Msg, receipts: Receipt[]): Status | null {
  if (!m.mine || m.kind === "system") return null;
  const others = receipts.filter((r) => r.joined_at <= m.created_at);
  if (!others.length) return "sent";
  if (others.every((r) => r.last_read_at && r.last_read_at >= m.created_at)) return "read";
  if (others.every((r) => r.delivered_at && r.delivered_at >= m.created_at)) return "delivered";
  return "sent";
}

function Avatar({ name, url, size: s = 40, group, online }: { name: string; url?: string | null; size?: number; group?: boolean; online?: boolean }) {
  const h = hue(name);
  return (
    <span className="mv-av" style={{ width: s, height: s, fontSize: s * 0.38, background: url ? undefined : `linear-gradient(135deg,hsl(${h} 62% 52%),hsl(${(h + 40) % 360} 70% 42%))` }}>
      {url ? (
        // eslint-disable-next-line @next/next/no-img-element -- API-hosted member photo
        <img src={url} alt="" />
      ) : group ? (
        <svg viewBox="0 0 24 24" width={s * 0.5} height={s * 0.5} fill="currentColor" aria-hidden><path d="M16 11a3 3 0 1 0-2.9-3.8A4 4 0 0 1 16 11Zm-8 0a3 3 0 1 0 0-6 3 3 0 0 0 0 6Zm0 2c-2.7 0-8 1.3-8 4v2h16v-2c0-2.7-5.3-4-8-4Zm8 0c-.3 0-.7 0-1.1.1A4.7 4.7 0 0 1 17 17v2h7v-2c0-2.7-5.3-4-8-4Z" /></svg>
      ) : (
        initials(name)
      )}
      {online && <i className="mv-dot" aria-label="online" />}
    </span>
  );
}

function Ticks({ s }: { s: Status | null | "pending" }) {
  if (!s) return null;
  if (s === "pending") return <svg className="mv-tick" viewBox="0 0 16 16" width="14" height="14" aria-label="sending"><circle cx="8" cy="8" r="6" fill="none" stroke="currentColor" strokeWidth="1.4" /><path d="M8 4.5V8l2.4 1.6" fill="none" stroke="currentColor" strokeWidth="1.4" /></svg>;
  const two = s !== "sent";
  return (
    <svg className={"mv-tick" + (s === "read" ? " read" : "")} viewBox="0 0 20 14" width="18" height="13" aria-label={s}>
      <path d="M1.5 7.5 5 11l7-8" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
      {two && <path d="M8 11l.5.5 8-9" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />}
    </svg>
  );
}

const Icon = {
  back: <svg viewBox="0 0 24 24" width="20" height="20"><path d="M15 5l-7 7 7 7" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" /></svg>,
  clip: <svg viewBox="0 0 24 24" width="20" height="20"><path d="M20.5 11.5 12 20a5.5 5.5 0 0 1-7.8-7.8l8.9-8.9a3.7 3.7 0 0 1 5.2 5.2l-8.9 8.9a1.8 1.8 0 0 1-2.6-2.6L15 6.6" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" /></svg>,
  mic: <svg viewBox="0 0 24 24" width="20" height="20"><rect x="9" y="3" width="6" height="11" rx="3" fill="currentColor" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" /></svg>,
  send: <svg viewBox="0 0 24 24" width="20" height="20"><path d="M3.4 20.4 21 12 3.4 3.6 3.4 10l12.6 2-12.6 2z" fill="currentColor" /></svg>,
  smile: <svg viewBox="0 0 24 24" width="20" height="20"><circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" strokeWidth="1.8" /><path d="M8 14.5c1 1.3 2.4 2 4 2s3-.7 4-2" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" /><circle cx="9" cy="10" r="1.2" fill="currentColor" /><circle cx="15" cy="10" r="1.2" fill="currentColor" /></svg>,
  plus: <svg viewBox="0 0 24 24" width="20" height="20"><path d="M12 5v14M5 12h14" stroke="currentColor" strokeWidth="2" strokeLinecap="round" /></svg>,
  search: <svg viewBox="0 0 24 24" width="18" height="18"><circle cx="11" cy="11" r="6.5" fill="none" stroke="currentColor" strokeWidth="1.9" /><path d="m16 16 4.5 4.5" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" /></svg>,
  dots: <svg viewBox="0 0 24 24" width="20" height="20"><circle cx="12" cy="5" r="1.8" fill="currentColor" /><circle cx="12" cy="12" r="1.8" fill="currentColor" /><circle cx="12" cy="19" r="1.8" fill="currentColor" /></svg>,
  close: <svg viewBox="0 0 24 24" width="18" height="18"><path d="M6 6l12 12M18 6 6 18" stroke="currentColor" strokeWidth="2" strokeLinecap="round" /></svg>,
  doc: <svg viewBox="0 0 24 24" width="26" height="26"><path d="M6 2h8l5 5v15H6z" fill="currentColor" opacity=".16" /><path d="M6 2h8l5 5v15H6zM14 2v5h5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" /></svg>,
  pin: <svg viewBox="0 0 24 24" width="13" height="13"><path d="M14 3l7 7-3 1-4 4 1 5-2 1-4-5-5 5-1-1 5-5-5-4 1-2 5 1 4-4z" fill="currentColor" /></svg>,
  mute: <svg viewBox="0 0 24 24" width="13" height="13"><path d="M4 9h4l5-4v14l-5-4H4zM17 9l4 6M21 9l-4 6" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" /></svg>,
};

function Linked({ text }: { text: string }) {
  const parts = text.split(/(https?:\/\/[^\s<]+)/g);
  return (
    <>
      {parts.map((p, i) =>
        /^https?:\/\//.test(p) ? (
          <a key={i} href={p} target="_blank" rel="noopener noreferrer nofollow">
            {p}
          </a>
        ) : (
          p
        ),
      )}
    </>
  );
}

/** Upload one file with progress (fetch has no upload progress). */
function uploadFile(file: Blob, name: string, voice: boolean, onProgress: (p: number) => void): Promise<Att> {
  return new Promise((resolve, reject) => {
    const fd = new FormData();
    fd.append("file", file, name);
    fd.append("voice", voice ? "true" : "false");
    const x = new XMLHttpRequest();
    x.open("POST", `${API_URL}/v1/chat/attachments`);
    x.withCredentials = true;
    x.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
    x.onload = () => {
      let body: unknown = null;
      try {
        body = JSON.parse(x.responseText);
      } catch {}
      if (x.status >= 200 && x.status < 300) resolve(body as Att);
      else reject(new ApiError(x.status, (body as { error?: { message?: string } })?.error?.message || "The file could not be sent."));
    };
    x.onerror = () => reject(new ApiError(0, "The file could not be sent. Check your connection."));
    x.send(fd);
  });
}

export function Messenger({ active, onUnread }: { active: boolean; onUnread: (n: number) => void }) {
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  // BE-21: the chat is for DCAB staff and active members; the API answers 403 to anyone else.
  const [denied, setDenied] = useState(false);
  // BE-25 (specs/backend/25_guest_chat.md): visitors chat without login as guests (one to one, text only)
  const [guest, setGuest] = useState(false);
  const [gName, setGName] = useState("");
  const [gPhone, setGPhone] = useState("");
  const [gBusy, setGBusy] = useState(false);
  const [gErr, setGErr] = useState("");
  const [view, setView] = useState<View>("list");
  const [chats, setChats] = useState<ChatS[]>([]);
  const [archived, setArchived] = useState(false);
  const [q, setQ] = useState("");
  const [cur, setCur] = useState<ChatS | null>(null);
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [receipts, setReceipts] = useState<Receipt[]>([]);
  const [typing, setTyping] = useState<string[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [reply, setReply] = useState<Msg | null>(null);
  const [editing, setEditing] = useState<Msg | null>(null);
  const [menu, setMenu] = useState<string | null>(null);
  const [emojiOpen, setEmojiOpen] = useState(false);
  const [progress, setProgress] = useState<{ name: string; p: number } | null>(null);
  const [rec, setRec] = useState<{ started: number } | null>(null);
  const [err, setErr] = useState("");
  const [people, setPeople] = useState<Person[]>([]);
  const [pq, setPq] = useState("");
  const [picked, setPicked] = useState<Person[]>([]);
  const [gTitle, setGTitle] = useState("");
  const [detail, setDetail] = useState<Detail | null>(null);
  const [fwd, setFwd] = useState<Msg | null>(null);
  const [fwdTo, setFwdTo] = useState<string[]>([]);
  const [find, setFind] = useState<string | null>(null);
  const [found, setFound] = useState<Msg[]>([]);
  const [lightbox, setLightbox] = useState<Att | null>(null);
  const [now, setNow] = useState(0); // set from timers and clicks (no clock reads during render or prerender)

  const since = useRef<string | null>(null);
  const curId = useRef<string | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const atBottom = useRef(true);
  const lastTyping = useRef(0);
  const recorder = useRef<MediaRecorder | null>(null);
  const fileIn = useRef<HTMLInputElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);

  const visible = () => typeof document === "undefined" || document.visibilityState === "visible";

  useEffect(() => {
    getMe().then(setMe, () => setMe(null));
  }, []);
  useEffect(() => {
    if (!me) return;
    api<{ guest: boolean }>("/v1/chat/me").then(
      (r) => setGuest(r.guest),
      () => setGuest(false),
    );
  }, [me]);
  const startGuest = async (e: React.FormEvent) => {
    e.preventDefault();
    setGBusy(true);
    setGErr("");
    try {
      await api("/v1/chat/guest", { method: "POST", json: { full_name: gName, phone: gPhone } });
      setMe(await getMe());
    } catch (x) {
      setGErr(x instanceof Error ? x.message : "Could not start the chat. Please try again.");
    } finally {
      setGBusy(false);
    }
  };

  // Badge: unread chats (muted ones left out), also while the tab is closed.
  useEffect(() => {
    if (!me || denied) return;
    const poll = () =>
      visible() &&
      api<{ unread_chats: number }>("/v1/chat/unread").then(
        (r) => onUnread(r.unread_chats),
        (e) => e instanceof ApiError && e.status === 403 && setDenied(true),
      );
    poll();
    const t = setInterval(poll, active ? 10000 : 30000);
    return () => clearInterval(t);
  }, [me, denied, active, onUnread]);

  const loadChats = useCallback(() => {
    if (!me || denied) return Promise.resolve();
    const p = new URLSearchParams({ archived: String(archived) });
    if (q.trim().length >= 2) p.set("q", q.trim());
    return api<{ items: ChatS[] }>(`/v1/chat/chats?${p}`).then(
      (r) => {
        setChats(r.items);
        setCur((c) => (c ? r.items.find((x) => x.id === c.id) || c : c));
      },
      (e) => e instanceof ApiError && e.status === 403 && setDenied(true),
    );
  }, [me, denied, archived, q]);

  useEffect(() => {
    if (!me || denied || !active) return;
    loadChats();
    const t = setInterval(() => visible() && loadChats(), 6000);
    return () => clearInterval(t);
  }, [me, denied, active, loadChats]);

  const merge = useCallback((items: Msg[]) => {
    if (!items.length) return;
    setMsgs((old) => {
      const map = new Map(old.filter((m) => !m.pending).map((m) => [m.id, m]));
      for (const m of items) map.set(m.id, m);
      const pend = old.filter((m) => m.pending);
      return [...map.values(), ...pend].sort(sortMsgs);
    });
  }, []);

  const markRead = useCallback((id: string) => {
    api(`/v1/chat/chats/${id}/read`, { method: "POST" }).catch(() => {});
  }, []);

  // The open chat: new and changed messages every 3 s.
  useEffect(() => {
    if (!me || !active || view === "list" || !cur) return;
    const id = cur.id;
    const t = setInterval(() => {
      if (!visible() || !since.current || curId.current !== id) return;
      api<Page>(`/v1/chat/chats/${id}/messages?since=${encodeURIComponent(since.current)}`).then((r) => {
        if (curId.current !== id) return;
        since.current = r.next_since;
        setReceipts(r.receipts);
        setTyping(r.typing);
        merge(r.items);
        if (r.items.some((m) => !m.mine)) markRead(id);
      }, () => {});
    }, 3000);
    return () => clearInterval(t);
  }, [me, active, view, cur, merge, markRead]);

  // Re-render every 30 s so "online" and times stay fresh.
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 15000);
    return () => clearInterval(t);
  }, []);

  useEffect(() => {
    const el = box.current;
    if (el && atBottom.current) el.scrollTop = el.scrollHeight;
  }, [msgs, typing, view]);

  const openChat = useCallback(
    (c: ChatS) => {
      setCur(c);
      curId.current = c.id;
      setView("chat");
      setMsgs([]);
      setReceipts([]);
      setTyping([]);
      setReply(null);
      setEditing(null);
      setFind(null);
      setFound([]);
      setText("");
      setErr("");
      atBottom.current = true;
      since.current = null;
      api<Page>(`/v1/chat/chats/${c.id}/messages?limit=40`).then(
        (r) => {
          if (curId.current !== c.id) return;
          setMsgs(r.items);
          setReceipts(r.receipts);
          setTyping(r.typing);
          setCursor(r.next_cursor);
          since.current = r.next_since;
          markRead(c.id);
          setChats((l) => l.map((x) => (x.id === c.id ? { ...x, unread: 0 } : x)));
        },
        (e) => setErr(errText(e)),
      );
    },
    [markRead],
  );

  const older = () => {
    if (!cur || !cursor) return;
    const el = box.current;
    const h = el?.scrollHeight || 0;
    api<Page>(`/v1/chat/chats/${cur.id}/messages?limit=40&before=${encodeURIComponent(cursor)}`).then((r) => {
      setCursor(r.next_cursor);
      atBottom.current = false;
      merge(r.items);
      requestAnimationFrame(() => {
        if (el) el.scrollTop = el.scrollHeight - h;
      });
    }, () => {});
  };

  const back = () => {
    curId.current = null;
    setCur(null);
    setView("list");
    setDetail(null);
    loadChats();
  };

  // --- sending --------------------------------------------------------------------------------------------------
  const sendBody = async (body: string | null, attachment_id?: string, att?: Att) => {
    if (!cur) return;
    const temp: Msg = {
      id: `tmp-${Date.now()}`, chat_id: cur.id, sender_id: me!.id, sender_name: "You", mine: true, kind: attachment_id ? "attachment" : "text",
      body, attachment: att || null, reply_to: reply ? { id: reply.id, sender_name: reply.sender_name, kind: reply.kind, preview: reply.body || reply.attachment?.file_name || "" } : null,
      forwarded: false, edited: false, deleted: false, reactions: [], status: null, created_at: new Date().toISOString(), updated_at: "", pending: true,
    };
    atBottom.current = true;
    setMsgs((m) => [...m, temp]);
    const reply_to_id = reply?.id;
    setReply(null);
    try {
      const m = await api<Msg>(`/v1/chat/chats/${cur.id}/messages`, { method: "POST", json: { body, attachment_id, reply_to_id } });
      setMsgs((l) => [...l.filter((x) => x.id !== temp.id && x.id !== m.id), m].sort(sortMsgs));
      loadChats();
    } catch (e) {
      setMsgs((l) => l.filter((x) => x.id !== temp.id));
      setErr(errText(e));
    }
  };

  const submit = async () => {
    const body = text.trim();
    if (!body || !cur) return;
    setErr("");
    setEmojiOpen(false);
    if (editing) {
      const id = editing.id;
      setEditing(null);
      setText("");
      try {
        merge([await api<Msg>(`/v1/chat/chats/${cur.id}/messages/${id}`, { method: "PATCH", json: { body } })]);
      } catch (e) {
        setErr(errText(e));
      }
      return;
    }
    setText("");
    await sendBody(body);
  };

  const onType = (v: string) => {
    setText(v);
    if (cur && v && Date.now() - lastTyping.current > 4000) {
      lastTyping.current = Date.now();
      api(`/v1/chat/chats/${cur.id}/typing`, { method: "POST" }).catch(() => {});
    }
  };

  const sendFiles = async (files: FileList | File[]) => {
    for (const f of Array.from(files).slice(0, 10)) {
      setErr("");
      setProgress({ name: f.name, p: 0 });
      try {
        const att = await uploadFile(f, f.name, false, (p) => setProgress({ name: f.name, p }));
        setProgress(null);
        const caption = text.trim() || null;
        if (caption) setText("");
        await sendBody(caption, att.id, att);
      } catch (e) {
        setProgress(null);
        setErr(errText(e));
      }
    }
  };

  const startRec = async () => {
    setErr("");
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") return setErr("Voice messages are not supported in this browser.");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const type = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"].find((t) => MediaRecorder.isTypeSupported(t));
      const r = new MediaRecorder(stream, type ? { mimeType: type } : undefined);
      const parts: Blob[] = [];
      r.ondataavailable = (e) => e.data.size && parts.push(e.data);
      r.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const cancelled = (r as MediaRecorder & { cancelled?: boolean }).cancelled;
        if (cancelled || !parts.length) return;
        const blob = new Blob(parts, { type: r.mimeType });
        const ext = r.mimeType.includes("mp4") ? "m4a" : r.mimeType.includes("ogg") ? "ogg" : "webm";
        setProgress({ name: "Voice message", p: 0 });
        try {
          const att = await uploadFile(blob, `voice.${ext}`, true, (p) => setProgress({ name: "Voice message", p }));
          setProgress(null);
          await sendBody(null, att.id, att);
        } catch (e) {
          setProgress(null);
          setErr(errText(e));
        }
      };
      recorder.current = r;
      r.start();
      setRec({ started: Date.now() });
    } catch {
      setErr("Allow the microphone to record a voice message.");
    }
  };
  const stopRec = (cancel: boolean) => {
    const r = recorder.current;
    if (r) {
      (r as MediaRecorder & { cancelled?: boolean }).cancelled = cancel;
      r.stop();
    }
    recorder.current = null;
    setRec(null);
  };

  // --- message actions ------------------------------------------------------------------------------------------
  const act = async (fn: () => Promise<Msg | Msg[]>) => {
    setMenu(null);
    setErr("");
    try {
      const r = await fn();
      merge(Array.isArray(r) ? r : [r]);
    } catch (e) {
      setErr(errText(e));
    }
  };
  const react = (m: Msg, emoji: string | null) =>
    act(() => api<Msg>(`/v1/chat/chats/${m.chat_id}/messages/${m.id}/reaction`, { method: "PUT", json: { emoji } }));
  const del = (m: Msg) => confirm("Delete this message for everyone?") && act(() => api<Msg>(`/v1/chat/chats/${m.chat_id}/messages/${m.id}/delete`, { method: "POST" }));

  const settings = async (patch: Partial<{ pinned: boolean; archived: boolean; muted: boolean }>, c = cur) => {
    if (!c) return;
    setMenu(null);
    try {
      const s = await api<ChatS>(`/v1/chat/chats/${c.id}/settings`, { method: "PUT", json: patch });
      if (cur?.id === s.id) setCur(s);
      loadChats();
    } catch (e) {
      setErr(errText(e));
    }
  };

  // --- people, groups, info ------------------------------------------------------------------------------------
  useEffect(() => {
    if (!me || (view !== "new" && view !== "group" && view !== "info")) return;
    const t = setTimeout(() => {
      const p = new URLSearchParams({ limit: "30" });
      if (pq.trim().length >= 2) p.set("q", pq.trim());
      api<{ items: Person[] }>(`/v1/chat/people?${p}`).then((r) => setPeople(r.items), () => setPeople([]));
    }, 250);
    return () => clearTimeout(t);
  }, [me, view, pq]);

  const startDirect = async (p: Person) => {
    try {
      openChat(await api<ChatS>("/v1/chat/chats/direct", { method: "POST", json: { user_id: p.id } }));
    } catch (e) {
      setErr(errText(e));
    }
  };
  const createGroup = async () => {
    setErr("");
    try {
      const c = await api<ChatS>("/v1/chat/chats/group", { method: "POST", json: { title: gTitle.trim(), user_ids: picked.map((p) => p.id) } });
      setPicked([]);
      setGTitle("");
      openChat(c);
    } catch (e) {
      setErr(errText(e));
    }
  };
  const openInfo = async () => {
    if (!cur) return;
    setMenu(null);
    setPq("");
    setPicked([]);
    try {
      setDetail(await api<Detail>(`/v1/chat/chats/${cur.id}`));
      setView("info");
    } catch (e) {
      setErr(errText(e));
    }
  };
  const infoDo = async (path: string, method: "POST" | "PATCH" = "POST", json?: unknown) => {
    if (!cur) return;
    setErr("");
    try {
      const r = await api<Detail | ChatS>(`/v1/chat/chats/${cur.id}${path}`, { method, json });
      if ("participants" in r) setDetail(r);
      else setDetail(await api<Detail>(`/v1/chat/chats/${cur.id}`));
      loadChats();
    } catch (e) {
      setErr(errText(e));
    }
  };
  const block = async (blocked: boolean) => {
    if (!cur?.other_user_id) return;
    if (blocked && !confirm(`Block ${cur.title}? Neither of you can send messages in this chat until you unblock.`)) return;
    try {
      await api(`/v1/chat/blocks/${cur.other_user_id}`, { method: "PUT", json: { blocked } });
      setCur({ ...cur, blocked });
      loadChats();
      if (view === "info") setDetail(await api<Detail>(`/v1/chat/chats/${cur.id}`));
    } catch (e) {
      setErr(errText(e));
    }
  };
  const deleteChat = async () => {
    if (!cur || !confirm("Delete this chat? Its messages are removed from your screen; the other people keep theirs.")) return;
    await api(`/v1/chat/chats/${cur.id}/delete`, { method: "POST" }).catch(() => {});
    back();
  };

  const doForward = async () => {
    if (!fwd || !fwdTo.length) return;
    try {
      await api(`/v1/chat/chats/${fwd.chat_id}/messages/${fwd.id}/forward`, { method: "POST", json: { chat_ids: fwdTo } });
      setFwd(null);
      setFwdTo([]);
      setView("chat");
      loadChats();
    } catch (e) {
      setErr(errText(e));
    }
  };

  useEffect(() => {
    if (find === null || !cur || find.trim().length < 2) return;
    const t = setTimeout(() => {
      api<Page>(`/v1/chat/chats/${cur.id}/messages?q=${encodeURIComponent(find.trim())}&limit=30`).then((r) => setFound(r.items), () => {});
    }, 300);
    return () => clearTimeout(t);
  }, [find, cur]);

  const shown = useMemo(() => {
    const out: { m: Msg; sep: boolean; first: boolean }[] = [];
    msgs.forEach((raw, i) => {
      const m = raw.pending ? raw : { ...raw, status: statusOf(raw, receipts) };
      const prev = msgs[i - 1];
      const sep = !prev || dayKey(prev.created_at) !== dayKey(m.created_at);
      out.push({ m, sep, first: !prev || prev.sender_id !== m.sender_id || sep || prev.kind === "system" });
    });
    return out;
  }, [msgs, receipts]);
  const fwdChats = useMemo(() => chats.filter((c) => c.active && !c.blocked), [chats]);

  // --- render ---------------------------------------------------------------------------------------------------
  if (me === undefined) return <div className="mv-empty">Loading…</div>;
  if (me === null)
    return (
      <div className="mv-empty mv-signin">
        <div className="mv-hero">💬</div>
        <b>Chat with DCAB members and staff</b>
        <p className="mute">No login needed: type your name and mobile number to start.</p>
        <form onSubmit={startGuest} style={{ display: "grid", gap: 8, width: "min(300px, 100%)" }}>
          <input className="field" style={{ margin: 0 }} required minLength={2} maxLength={80} placeholder="Your name" aria-label="Your name" value={gName} onChange={(e) => setGName(e.target.value)} />
          <input className="field" style={{ margin: 0 }} required inputMode="tel" maxLength={20} placeholder="Mobile number, e.g. 01712345678" aria-label="Mobile number" value={gPhone} onChange={(e) => setGPhone(e.target.value)} />
          {gErr && <small style={{ color: "#a32b2b" }}>{gErr}</small>}
          <button className="btn" disabled={gBusy}>
            {gBusy ? "Starting…" : "Start chatting"}
          </button>
        </form>
        <small className="mute" style={{ maxWidth: 300 }}>The people you message see your name and mobile number.</small>
        <a className="mute" href={`/login?next=${encodeURIComponent(typeof window === "undefined" ? "/" : window.location.pathname)}`} style={{ fontSize: 13 }}>
          DCAB member? Sign in
        </a>
      </div>
    );

  if (denied)
    return (
      <div className="mv-empty mv-signin">
        <div className="mv-hero">💬</div>
        <b>Chat is for DCAB members and staff</b>
        <p className="mute">It opens once your membership is approved.</p>
        <a className="btn" href="/apply">
          Apply for membership
        </a>
      </div>
    );

  const subtitle = (c: ChatS) =>
    c.typing.length ? (c.kind === "group" ? `${c.typing[0]} is typing…` : "typing…") : c.kind === "direct" ? seen(c) : detail?.chat.id === c.id ? `${detail.participants.length} people` : "tap for group info";

  const list = (
    <div className="mv-list">
      <div className="mv-bar">
        <b>{archived ? "Archived" : "Chats"}</b>
        <span className="mv-acts">
          {!guest && (
            <button type="button" className="mv-ib" title="New group" onClick={() => (setView("group"), setPq(""), setPicked([]), setGTitle(""))}>
              <Avatar name="g" group size={22} />
            </button>
          )}
          <button type="button" className="mv-ib mv-fabn" title="New chat" onClick={() => (setView("new"), setPq(""))}>
            {Icon.plus}
          </button>
        </span>
      </div>
      <label className="mv-search">
        {Icon.search}
        <input placeholder="Search chats and messages" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search chats" />
      </label>
      <div className="mv-tabs2">
        <button type="button" className={archived ? "" : "on"} onClick={() => setArchived(false)}>
          All
        </button>
        <button type="button" className={archived ? "on" : ""} onClick={() => setArchived(true)}>
          Archived
        </button>
      </div>
      <div className="mv-items">
        {chats.length === 0 && (
          <div className="mv-empty">
            <p className="mute">{archived ? "No archived chats." : q ? "Nothing found." : "No chats yet."}</p>
            {!archived && !q && (
              <button type="button" className="btn" onClick={() => (setView("new"), setPq(""))}>
                Start a chat
              </button>
            )}
          </div>
        )}
        {chats.map((c) => (
          <button type="button" key={c.id} className={"mv-row" + (cur?.id === c.id ? " cur" : "")} onClick={() => openChat(c)}>
            <Avatar name={c.title} url={c.photo_url} group={c.kind === "group"} online={c.kind === "direct" && c.online} size={46} />
            <span className="mv-rmain">
              <span className="mv-rtop">
                <b>{c.title}</b>
                <small className={c.unread ? "hot" : ""}>{c.last_message ? shortTime(c.last_message.created_at) : ""}</small>
              </span>
              <span className="mv-rbot">
                <span className={"mv-prev" + (c.typing.length ? " typing" : "")}>
                  {c.typing.length ? (
                    c.kind === "group" ? `${c.typing[0]} is typing…` : "typing…"
                  ) : c.last_message ? (
                    <>
                      {c.last_message.mine && c.last_message.kind !== "system" && <Ticks s={c.last_message.status} />}
                      {c.kind === "group" && c.last_message.kind !== "system" && !c.last_message.mine && `${c.last_message.sender_name.split(" ")[0]}: `}
                      {c.last_message.preview}
                    </>
                  ) : (
                    "Say hello 👋"
                  )}
                </span>
                {c.muted && <span className="mv-flag">{Icon.mute}</span>}
                {c.pinned && <span className="mv-flag">{Icon.pin}</span>}
                {c.unread > 0 && <span className={"mv-badge" + (c.muted ? " muted" : "")}>{c.unread > 99 ? "99+" : c.unread}</span>}
              </span>
            </span>
          </button>
        ))}
      </div>
    </div>
  );

  const header = (title: string, sub?: string) => (
    <div className="mv-bar">
      <button type="button" className="mv-ib" onClick={() => (cur && view !== "chat" && view !== "new" && view !== "group" ? setView("chat") : back())} aria-label="Back">
        {Icon.back}
      </button>
      <span className="mv-ttl">
        <b>{title}</b>
        {sub && <small>{sub}</small>}
      </span>
    </div>
  );

  const pickPeople = (
    <>
      <label className="mv-search">
        {Icon.search}
        <input autoFocus placeholder="Search people by name or organisation" value={pq} onChange={(e) => setPq(e.target.value)} aria-label="Search people" />
      </label>
      {picked.length > 0 && (
        <div className="mv-picked">
          {picked.map((p) => (
            <button type="button" key={p.id} className="chip on" onClick={() => setPicked((l) => l.filter((x) => x.id !== p.id))}>
              {p.name} ✕
            </button>
          ))}
        </div>
      )}
    </>
  );

  let pane: React.ReactNode = null;
  if (view === "new")
    pane = (
      <div className="mv-pane">
        {header("New chat", "People in DCAB")}
        {pickPeople}
        <div className="mv-items">
          {!guest && (
            <button type="button" className="mv-row" onClick={() => (setView("group"), setPicked([]))}>
              <Avatar name="New group" group size={42} />
              <span className="mv-rmain">
                <b>New group</b>
              </span>
            </button>
          )}
          {people.map((p) => <PersonRow key={p.id} p={p} onClick={() => startDirect(p)} />)}
          {people.length === 0 && <p className="mv-empty mute">No one found.</p>}
        </div>
      </div>
    );
  else if (view === "group")
    pane = (
      <div className="mv-pane">
        {header("New group", picked.length ? `${picked.length} selected` : "Add people")}
        <input className="field mv-gname" placeholder="Group name" maxLength={80} value={gTitle} onChange={(e) => setGTitle(e.target.value)} aria-label="Group name" />
        {pickPeople}
        <div className="mv-items">
          {people.map((p) => <PersonRow key={p.id} p={p} onClick={() => setPicked((l) => (l.some((x) => x.id === p.id) ? l.filter((x) => x.id !== p.id) : [...l, p]))} on={picked.some((x) => x.id === p.id)} />)}
        </div>
        <div className="mv-foot">
          <button type="button" className="btn" disabled={!gTitle.trim() || !picked.length} onClick={createGroup}>
            Create group
          </button>
        </div>
      </div>
    );
  else if (view === "forward" && fwd)
    pane = (
      <div className="mv-pane">
        {header("Forward to…", `${fwdTo.length} of 5 selected`)}
        <div className="mv-items">
          {fwdChats.map((c) => (
            <button type="button" key={c.id} className={"mv-row" + (fwdTo.includes(c.id) ? " cur" : "")} onClick={() => setFwdTo((l) => (l.includes(c.id) ? l.filter((x) => x !== c.id) : l.length < 5 ? [...l, c.id] : l))}>
              <Avatar name={c.title} url={c.photo_url} group={c.kind === "group"} size={42} />
              <span className="mv-rmain">
                <b>{c.title}</b>
              </span>
              <span className={"mv-check" + (fwdTo.includes(c.id) ? " on" : "")}>✓</span>
            </button>
          ))}
        </div>
        <div className="mv-foot">
          <button type="button" className="btn" disabled={!fwdTo.length} onClick={doForward}>
            Forward
          </button>
        </div>
      </div>
    );
  else if (view === "info" && cur && detail) {
    const admin = detail.chat.role === "admin" && detail.chat.active;
    pane = (
      <div className="mv-pane">
        {header(cur.kind === "group" ? "Group info" : "Contact info")}
        <div className="mv-items">
          <div className="mv-info">
            <Avatar name={cur.title} url={cur.photo_url} group={cur.kind === "group"} size={84} />
            {cur.kind === "group" && admin ? (
              <input
                className="field mv-gname"
                defaultValue={cur.title}
                maxLength={80}
                aria-label="Group name"
                onBlur={(e) => e.target.value.trim() && e.target.value.trim() !== cur.title && infoDo("", "PATCH", { title: e.target.value.trim() })}
              />
            ) : (
              <b className="mv-big">{cur.title}</b>
            )}
            <small className="mute">{cur.kind === "group" ? `Group · ${detail.participants.length} people` : seen(cur) || detail.participants.find((p) => p.person.id === cur.other_user_id)?.person.subtitle}</small>
          </div>
          <div className="mv-opts">
            <button type="button" onClick={() => settings({ muted: !cur.muted })}>{cur.muted ? "Unmute notifications" : "Mute notifications"}</button>
            <button type="button" onClick={() => settings({ pinned: !cur.pinned })}>{cur.pinned ? "Unpin chat" : "Pin chat"}</button>
            <button type="button" onClick={() => settings({ archived: !cur.archived })}>{cur.archived ? "Unarchive chat" : "Archive chat"}</button>
          </div>
          {cur.kind === "group" && (
            <>
              <div className="mv-sec">{detail.participants.length} people</div>
              {admin && (
                <div className="mv-add">
                  {pickPeople}
                  {pq.trim().length >= 2 &&
                    people
                      .filter((p) => !detail.participants.some((x) => x.person.id === p.id))
                      .slice(0, 6)
                      .map((p) => <PersonRow key={p.id} p={p} onClick={() => setPicked((l) => (l.some((x) => x.id === p.id) ? l : [...l, p]))} on={picked.some((x) => x.id === p.id)} />)}
                  {picked.length > 0 && (
                    <button type="button" className="btn" onClick={() => infoDo("/participants", "POST", { user_ids: picked.map((p) => p.id) }).then(() => (setPicked([]), setPq("")))}>
                      Add {picked.length} {picked.length === 1 ? "person" : "people"}
                    </button>
                  )}
                </div>
              )}
              {detail.participants.map(({ person: p, role }) => (
                <div key={p.id} className="mv-row static">
                  <Avatar name={p.name} url={p.photo_url} online={p.online} size={40} />
                  <span className="mv-rmain">
                    <span className="mv-rtop">
                      <b>{p.id === me.id ? "You" : p.name}</b>
                      {role === "admin" && <span className="mv-pill">Group admin</span>}
                    </span>
                    <span className="mv-prev">{p.subtitle || p.badge || " "}</span>
                  </span>
                  {admin && p.id !== me.id && (
                    <span className="mv-acts">
                      <button type="button" className="mini" onClick={() => infoDo(`/participants/${p.id}/role`, "POST", { role: role === "admin" ? "member" : "admin" })}>
                        {role === "admin" ? "Dismiss admin" : "Make admin"}
                      </button>
                      <button type="button" className="mini" onClick={() => confirm(`Remove ${p.name} from the group?`) && infoDo(`/participants/${p.id}/remove`)}>
                        Remove
                      </button>
                    </span>
                  )}
                </div>
              ))}
            </>
          )}
          <div className="mv-opts danger">
            {cur.kind === "group" && detail.chat.active && (
              <button type="button" onClick={() => confirm("Exit this group?") && infoDo("/leave")}>
                Exit group
              </button>
            )}
            {cur.kind === "direct" && <button type="button" onClick={() => block(!cur.blocked)}>{cur.blocked ? `Unblock ${cur.title}` : `Block ${cur.title}`}</button>}
            <button type="button" onClick={deleteChat}>
              Delete chat
            </button>
          </div>
        </div>
      </div>
    );
  } else if (view === "chat" && cur) {
    const canSend = cur.active && !cur.blocked;
    pane = (
      <div className="mv-pane mv-conv">
        <div className="mv-bar">
          <button type="button" className="mv-ib mv-backm" onClick={back} aria-label="Back to chats">
            {Icon.back}
          </button>
          <button type="button" className="mv-who" onClick={openInfo}>
            <Avatar name={cur.title} url={cur.photo_url} group={cur.kind === "group"} online={cur.kind === "direct" && cur.online} size={38} />
            <span className="mv-ttl">
              <b>{cur.title}</b>
              <small className={typing.length ? "typing" : ""}>{typing.length ? (cur.kind === "group" ? `${typing.join(", ")} typing…` : "typing…") : subtitle(cur)}</small>
            </span>
          </button>
          <button type="button" className="mv-ib" title="Search in chat" onClick={() => setFind(find === null ? "" : null)}>
            {Icon.search}
          </button>
          <span className="mv-menuw">
            <button type="button" className="mv-ib" aria-label="Chat menu" onClick={() => setMenu(menu === "chat" ? null : "chat")}>
              {Icon.dots}
            </button>
            {menu === "chat" && (
              <div className="mv-menu" onMouseLeave={() => setMenu(null)}>
                <button type="button" onClick={openInfo}>{cur.kind === "group" ? "Group info" : "Contact info"}</button>
                <button type="button" onClick={() => settings({ muted: !cur.muted })}>{cur.muted ? "Unmute" : "Mute"}</button>
                <button type="button" onClick={() => settings({ pinned: !cur.pinned })}>{cur.pinned ? "Unpin" : "Pin"}</button>
                <button type="button" onClick={() => settings({ archived: !cur.archived })}>{cur.archived ? "Unarchive" : "Archive"}</button>
                {cur.kind === "direct" && <button type="button" onClick={() => (setMenu(null), block(!cur.blocked))}>{cur.blocked ? "Unblock" : "Block"}</button>}
                <button type="button" className="danger" onClick={() => (setMenu(null), deleteChat())}>
                  Delete chat
                </button>
              </div>
            )}
          </span>
        </div>
        {find !== null && (
          <div className="mv-find">
            <label className="mv-search">
              {Icon.search}
              <input autoFocus placeholder="Search messages" value={find} onChange={(e) => setFind(e.target.value)} aria-label="Search messages" />
            </label>
            {find.trim().length >= 2 && found.length > 0 && (
              <div className="mv-found">
                {found.map((m) => (
                  <div key={m.id}>
                    <small className="mute">
                      {m.mine ? "You" : m.sender_name} · {dayLabel(m.created_at)} {TIME.format(new Date(m.created_at))}
                    </small>
                    <span>{m.body}</span>
                  </div>
                ))}
              </div>
            )}
            {find.trim().length >= 2 && found.length === 0 && <small className="mute">No messages found.</small>}
          </div>
        )}
        <div
          className="mv-msgs"
          ref={box}
          onScroll={(e) => {
            const el = e.currentTarget;
            atBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
          }}
        >
          {cursor && (
            <button type="button" className="mv-older" onClick={older}>
              Load earlier messages
            </button>
          )}
          {shown.map(({ m, sep, first }) => {
            if (m.kind === "system")
              return (
                <div key={m.id}>
                  {sep && <div className="mv-day">{dayLabel(m.created_at)}</div>}
                  <div className="mv-sys">{m.body}</div>
                </div>
              );
            const a = m.attachment;
            const mediaOnly = a && (a.kind === "image" || a.kind === "video") && !m.body;
            return (
              <div key={m.id}>
                {sep && <div className="mv-day">{dayLabel(m.created_at)}</div>}
                <div className={"mv-m" + (m.mine ? " me" : "") + (first ? " first" : "")}>
                  <div className={"mv-b" + (mediaOnly ? " media" : "") + (m.deleted ? " del" : "")}>
                    {first && cur.kind === "group" && !m.mine && (
                      <b className="mv-from" style={{ color: `hsl(${hue(m.sender_name)} 55% 38%)` }}>
                        {m.sender_name}
                      </b>
                    )}
                    {m.forwarded && !m.deleted && <small className="mv-fw">↪ Forwarded</small>}
                    {m.reply_to && !m.deleted && (
                      <div className="mv-quote">
                        <b>{m.reply_to.sender_name}</b>
                        <span>{m.reply_to.preview}</span>
                      </div>
                    )}
                    {m.deleted ? (
                      <i className="mute">🚫 {m.mine ? "You deleted this message" : "This message was deleted"}</i>
                    ) : (
                      <>
                        {a?.kind === "image" && (
                          <button type="button" className="mv-img" onClick={() => setLightbox(a)} style={{ aspectRatio: a.width && a.height ? `${a.width}/${a.height}` : undefined }}>
                            {/* eslint-disable-next-line @next/next/no-img-element -- private chat file from the API */}
                            <img src={a.url} alt={a.file_name} loading="lazy" />
                          </button>
                        )}
                        {a?.kind === "video" && <video className="mv-video" src={a.url} controls preload="metadata" />}
                        {(a?.kind === "audio" || a?.kind === "voice") && (
                          <div className="mv-audio">
                            {a.kind === "voice" ? <span className="mv-vic">{Icon.mic}</span> : <span className="mv-vic">♪</span>}
                            <audio src={a.url} controls preload="metadata" />
                          </div>
                        )}
                        {a?.kind === "document" && (
                          <a className="mv-doc" href={`${a.url}?download=1`} download={a.file_name}>
                            <span className="mv-dic">{Icon.doc}</span>
                            <span>
                              <b>{a.file_name}</b>
                              <small>
                                {a.file_name.split(".").pop()?.toUpperCase()} · {size(a.size_bytes)}
                              </small>
                            </span>
                            <span className="mv-dl">⤓</span>
                          </a>
                        )}
                        {m.body && (
                          <span className="mv-text">
                            <Linked text={m.body} />
                          </span>
                        )}
                      </>
                    )}
                    <span className="mv-meta">
                      {m.edited && !m.deleted && "edited · "}
                      {TIME.format(new Date(m.created_at))}
                      <Ticks s={m.pending ? "pending" : m.deleted ? null : m.status} />
                    </span>
                    {!m.pending && !m.deleted && (
                      <span className="mv-menuw mv-mbtn">
                        <button type="button" aria-label="Message menu" onClick={() => (setNow(Date.now()), setMenu(menu === m.id ? null : m.id))}>
                          ⌄
                        </button>
                        {menu === m.id && (
                          <div className={"mv-menu" + (m.mine ? " left" : "")} onMouseLeave={() => setMenu(null)}>
                            {canSend && (
                              <div className="mv-reacts">
                                {REACTIONS.map((e) => (
                                  <button type="button" key={e} className={m.reactions.some((r) => r.mine && r.emoji === e) ? "on" : ""} onClick={() => react(m, m.reactions.some((r) => r.mine && r.emoji === e) ? null : e)}>
                                    {e}
                                  </button>
                                ))}
                              </div>
                            )}
                            {canSend && <button type="button" onClick={() => (setMenu(null), setReply(m), setEditing(null), input.current?.focus())}>Reply</button>}
                            {m.body && <button type="button" onClick={() => (setMenu(null), navigator.clipboard?.writeText(m.body || ""))}>Copy</button>}
                            {!guest && <button type="button" onClick={() => (setMenu(null), setFwd(m), setFwdTo([]), setView("forward"))}>Forward</button>}
                            {a && <a href={`${a.url}?download=1`} download={a.file_name} onClick={() => setMenu(null)}>Download</a>}
                            {m.mine && m.kind === "text" && now - new Date(m.created_at).getTime() < 15 * 60000 && (
                              <button type="button" onClick={() => (setMenu(null), setEditing(m), setReply(null), setText(m.body || ""), input.current?.focus())}>Edit</button>
                            )}
                            {m.mine && now - new Date(m.created_at).getTime() < 48 * 3600000 && (
                              <button type="button" className="danger" onClick={() => del(m)}>
                                Delete for everyone
                              </button>
                            )}
                          </div>
                        )}
                      </span>
                    )}
                  </div>
                  {m.reactions.length > 0 && (
                    <div className="mv-rx">
                      {m.reactions.map((r) => (
                        <button type="button" key={r.emoji} className={r.mine ? "on" : ""} disabled={!canSend} onClick={() => react(m, r.mine ? null : r.emoji)} title={r.mine ? "Remove your reaction" : "React"}>
                          {r.emoji}
                          {r.count > 1 && <small>{r.count}</small>}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            );
          })}
          {typing.length > 0 && (
            <div className="mv-m">
              <div className="mv-b mv-typing" aria-label="typing">
                <i />
                <i />
                <i />
              </div>
            </div>
          )}
        </div>
        {err && (
          <div className="mv-err" role="alert">
            {err}
            <button type="button" onClick={() => setErr("")} aria-label="Dismiss">
              {Icon.close}
            </button>
          </div>
        )}
        {progress && (
          <div className="mv-prog">
            <span>Sending {progress.name}…</span>
            <i style={{ width: `${Math.round(progress.p * 100)}%` }} />
          </div>
        )}
        {!canSend ? (
          <div className="mv-closed">
            {cur.blocked ? (
              <>
                You blocked this contact.{" "}
                <button type="button" className="mini" onClick={() => block(false)}>
                  Unblock
                </button>
              </>
            ) : (
              "You can't send messages to this group because you're no longer a participant."
            )}
          </div>
        ) : (
          <div
            className="mv-compose"
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              if (e.dataTransfer.files.length) sendFiles(e.dataTransfer.files);
            }}
          >
            {(reply || editing) && (
              <div className="mv-replybar">
                <div className="mv-quote">
                  <b>{editing ? "Edit message" : reply!.mine ? "You" : reply!.sender_name}</b>
                  <span>{(editing || reply)!.body || (editing || reply)!.attachment?.file_name}</span>
                </div>
                <button type="button" className="mv-ib" aria-label="Cancel" onClick={() => (setReply(null), editing && setText(""), setEditing(null))}>
                  {Icon.close}
                </button>
              </div>
            )}
            {emojiOpen && (
              <div className="mv-emoji">
                {EMOJI.map((e) => (
                  <button type="button" key={e} onClick={() => (setText((t) => t + e), input.current?.focus())}>
                    {e}
                  </button>
                ))}
              </div>
            )}
            {rec ? (
              <div className="mv-rec">
                <button type="button" className="mv-ib" aria-label="Cancel recording" onClick={() => stopRec(true)}>
                  {Icon.close}
                </button>
                <span className="mv-recdot" />
                <RecTimer started={rec.started} />
                <span className="mute">Recording…</span>
                <button type="button" className="mv-send" aria-label="Send voice message" onClick={() => stopRec(false)}>
                  {Icon.send}
                </button>
              </div>
            ) : (
              <div className="mv-row2">
                <button type="button" className="mv-ib" aria-label="Emoji" onClick={() => setEmojiOpen((o) => !o)}>
                  {Icon.smile}
                </button>
                {!editing && !guest && (
                  <button type="button" className="mv-ib" aria-label="Attach a file" onClick={() => fileIn.current?.click()}>
                    {Icon.clip}
                  </button>
                )}
                <input
                  ref={fileIn}
                  type="file"
                  multiple
                  hidden
                  accept="image/*,video/mp4,audio/*,.pdf,.docx,.xlsx,.pptx,.txt,.csv"
                  onChange={(e) => {
                    if (e.target.files?.length) sendFiles(e.target.files);
                    e.target.value = "";
                  }}
                />
                <textarea
                  ref={input}
                  rows={1}
                  className="mv-input"
                  placeholder={editing ? "Edit message" : "Type a message"}
                  aria-label="Message"
                  maxLength={4000}
                  value={text}
                  onChange={(e) => onType(e.target.value)}
                  onPaste={(e) => {
                    const files = Array.from(e.clipboardData.files);
                    if (files.length) {
                      e.preventDefault();
                      sendFiles(files);
                    }
                  }}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      submit();
                    }
                  }}
                />
                {text.trim() || editing || guest ? (
                  <button type="button" className="mv-send" aria-label={editing ? "Save" : "Send"} onClick={submit}>
                    {editing ? "✓" : Icon.send}
                  </button>
                ) : (
                  <button type="button" className="mv-send" aria-label="Record a voice message" onClick={startRec}>
                    {Icon.mic}
                  </button>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    );
  }

  return (
    <div className={"mv" + (view === "list" ? "" : " open")}>
      {list}
      {pane || (
        <div className="mv-pane mv-welcome">
          <div className="mv-hero">💬</div>
          <b>DCAB Chats</b>
          <p className="mute">Pick a chat, or start a new one with anyone in DCAB. Photos, documents and voice messages are shared privately with the people in the chat.</p>
        </div>
      )}
      {err && view !== "chat" && (
        <div className="mv-err floating" role="alert">
          {err}
          <button type="button" onClick={() => setErr("")} aria-label="Dismiss">
            {Icon.close}
          </button>
        </div>
      )}
      {lightbox && (
        <div className="mv-lb" role="dialog" aria-label={lightbox.file_name} onClick={() => setLightbox(null)}>
          {/* eslint-disable-next-line @next/next/no-img-element -- private chat file from the API */}
          <img src={lightbox.url} alt={lightbox.file_name} onClick={(e) => e.stopPropagation()} />
          <div className="mv-lbbar">
            <a className="mini" href={`${lightbox.url}?download=1`} download={lightbox.file_name} onClick={(e) => e.stopPropagation()}>
              Download
            </a>
            <button type="button" className="mini" onClick={() => setLightbox(null)}>
              Close
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

function PersonRow({ p, onClick, on }: { p: Person; onClick: () => void; on?: boolean }) {
  return (
    <button type="button" className={"mv-row" + (on ? " cur" : "")} onClick={onClick}>
      <Avatar name={p.name} url={p.photo_url} online={p.online} size={42} />
      <span className="mv-rmain">
        <span className="mv-rtop">
          <b>{p.name}</b>
          {p.badge && <span className={"mv-pill" + (p.badge === "DCAB staff" ? " staff" : "")}>{p.badge}</span>}
        </span>
        <span className="mv-prev">{p.subtitle || seen(p) || " "}</span>
      </span>
      {on !== undefined && <span className={"mv-check" + (on ? " on" : "")}>✓</span>}
    </button>
  );
}

function RecTimer({ started }: { started: number }) {
  const [now, setNow] = useState(started);
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(t);
  }, []);
  const s = Math.max(0, Math.floor((now - started) / 1000));
  return <b className="mv-rect">{`${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`}</b>;
}
