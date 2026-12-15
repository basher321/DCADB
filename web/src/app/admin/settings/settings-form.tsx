"use client";

import { useCallback, useEffect, useState } from "react";
import { toast } from "@/components/toast";
import { API_URL, api, can, getMe, type Me } from "@/lib/api";
import { ContactTab, HomeTab } from "./website-tabs";

type Setting = {
  key: string;
  label: string;
  group: "mail" | "sslcommerz" | "payments" | "llm" | "brand" | "whatsapp";
  secret: boolean;
  is_set: boolean;
  value: string | null;
  updated_at: string | null;
  updated_by: string | null;
};
type SiteRow = { key: string; value: unknown };
type SlideRow = { id: string; media_url: string | null; alt_text: string; link_url: string | null; display_order: number; is_active: boolean };


const TABS = ["Brand", "Home banners", "Home page", "Contact and social", "Signature", "Payments", "Mail", "AI assistant", "Backup"] as const;
type Tab = (typeof TABS)[number];
/** BE-20: website tabs for anyone with the site settings permission (admins); the rest stay super admin only.
 *  BE-22: Backup for admins and super admins. */
const tabsFor = (me: Me): Tab[] =>
  me.role === "super_admin"
    ? [...TABS]
    : [
        ...(can(me, "site_settings")
          ? (["Brand", ...(can(me, "content") ? (["Home banners"] as const) : []), "Home page", "Contact and social"] as Tab[])
          : []),
        ...(me.role === "admin" ? (["Backup"] as Tab[]) : []),
      ];

const full = (u: string | null | undefined) => (!u ? "" : u.startsWith("/") ? `${API_URL}${u}` : u);

/** Upload an image to the media library; returns its /v1/media/<id> path. */
async function uploadMedia(file: File, alt: string): Promise<{ id: string; path: string }> {
  const fd = new FormData();
  fd.append("file", file);
  fd.append("alt_text", alt);
  const m = await api<{ id: string }>("/v1/admin/media", { method: "POST", body: fd });
  return { id: m.id, path: `/v1/media/${m.id}` };
}

function Field({ s, onSaved }: { s: Setting; onSaved: (s: Partial<Setting> & { key: string }) => void }) {
  const [value, setValue] = useState(s.secret ? "" : s.value ?? "");
  const [busy, setBusy] = useState(false);
  const save = async (v: string | null) => {
    setBusy(true);
    try {
      const r = await api<{ key: string; is_set: boolean; value: string | null }>(`/v1/admin/settings/${s.key}`, { method: "PUT", json: { value: v } });
      onSaved(r);
      setValue(s.secret ? "" : r.value ?? "");
      toast(v ? `${s.label} saved` : `${s.label} cleared`);
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not save");
    } finally {
      setBusy(false);
    }
  };
  const multi = s.key === "payments.bank_details" || s.key === "whatsapp.numbers";
  const choice = s.key === "llm.enabled" ? ["true", "false"] : s.key === "sslcommerz.mode" ? ["sandbox", "live"] : s.key === "mail.smtp_security" ? ["ssl", "starttls", "none"] : null;
  return (
    <div style={{ marginBottom: 14 }}>
      <label className="mute" htmlFor={s.key} style={{ display: "block", fontSize: 13 }}>
        {s.label} {s.is_set ? <span className="tag">set</span> : <span className="tag w">not set</span>}
      </label>
      <div style={{ display: "flex", gap: 8, alignItems: "flex-start" }}>
        {choice ? (
          <select id={s.key} className="field" value={value} onChange={(e) => setValue(e.target.value)} style={{ flex: 1 }}>
            <option value="">Choose</option>
            {choice.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        ) : multi ? (
          <textarea id={s.key} className="field" rows={3} value={value} onChange={(e) => setValue(e.target.value)} style={{ flex: 1 }} />
        ) : (
          <input
            id={s.key}
            className="field"
            type={s.secret ? "password" : "text"}
            autoComplete={s.secret ? "new-password" : "off"}
            placeholder={s.secret && s.is_set ? "Saved. Type a new value to replace it" : ""}
            value={value}
            onChange={(e) => setValue(e.target.value)}
            style={{ flex: 1 }}
          />
        )}
        <button type="button" className="mini ok" disabled={busy || !value} onClick={() => save(value)}>
          Save
        </button>
        {s.is_set && (
          <button type="button" className="mini no" disabled={busy} onClick={() => save(null)}>
            Clear
          </button>
        )}
      </div>
      {s.updated_at && (
        <small className="mute">
          Changed {new Date(s.updated_at).toLocaleString("en-GB", { timeZone: "Asia/Dhaka" })}
          {s.updated_by ? ` by ${s.updated_by}` : ""}
        </small>
      )}
    </div>
  );
}

const BRAND_IMAGES: [string, string, string][] = [
  ["brand.logo_url", "Logo (header)", "PNG with a transparent background works best."],
  ["brand.logo_white_url", "White logo (footer)", "Shown on the dark blue footer."],
  ["brand.favicon_url", "Favicon (browser tab icon)", "A square PNG, at least 64 × 64."],
  ["brand.share_image_url", "Share image", "Shown when a page is shared on social media (1200 × 630)."],
  ["brand.cab_logo_url", "Cloud Association of Bangladesh logo", "Shown on the /cab page in place of the placeholder picture."],
  ["brand.bitpfc_logo_url", "Bangladesh ICT Professional Friends Club logo", "Shown on the /bdictpfc page in place of the placeholder picture."],
];
const BRAND_TEXT: [string, string][] = [
  ["site.name", "Organisation name"],
  ["site.short_name", "Short name"],
  ["site.tagline", "Tagline"],
];

function BrandTab({ site, reload }: { site: Record<string, unknown>; reload: () => void }) {
  const putSite = async (key: string, value: unknown, label: string) => {
    try {
      await api(`/v1/admin/site-settings/${key}`, { method: "PUT", json: { value } });
      toast(`${label} saved`);
      reload();
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not save");
    }
  };
  const [text, setText] = useState<Record<string, string>>({});
  const val = (k: string) => (text[k] ?? (typeof site[k] === "string" ? (site[k] as string) : ""));
  return (
    <div className="grid g2">
      <div className="card">
        <h3>Logos and images</h3>
        <p className="mute" style={{ margin: "6px 0 14px" }}>Uploaded images go to the media library and appear on the website within a minute.</p>
        {BRAND_IMAGES.map(([key, label, help]) => (
          <div key={key} style={{ marginBottom: 16 }}>
            <b style={{ fontSize: 14 }}>{label}</b>
            <div className="row" style={{ gap: 10, marginTop: 6 }}>
              {site[key] ? (
                <img src={full(site[key] as string)} alt={label} style={{ maxHeight: 48, maxWidth: 160, background: key.includes("white") ? "var(--navy)" : "transparent", padding: 4, borderRadius: 8 }} />
              ) : (
                <span className="mute" style={{ fontSize: 13 }}>Default</span>
              )}
              <label className="mini" style={{ cursor: "pointer" }}>
                Upload
                <input
                  type="file"
                  accept="image/png,image/jpeg,image/webp"
                  hidden
                  onChange={async (e) => {
                    const f = e.target.files?.[0];
                    e.target.value = "";
                    if (!f) return;
                    try {
                      const m = await uploadMedia(f, label);
                      await putSite(key, m.path, label);
                    } catch (err) {
                      toast(err instanceof Error ? err.message : "Upload failed");
                    }
                  }}
                />
              </label>
              {Boolean(site[key]) && (
                <button type="button" className="mini no" onClick={() => putSite(key, "", label)}>
                  Use default
                </button>
              )}
            </div>
            <small className="mute">{help}</small>
          </div>
        ))}
      </div>
      <div className="card">
        <h3>Name and colours</h3>
        {BRAND_TEXT.map(([key, label]) => (
          <div key={key} style={{ marginBottom: 12 }}>
            <label className="mute" style={{ fontSize: 13 }} htmlFor={key}>
              {label}
            </label>
            <div style={{ display: "flex", gap: 8 }}>
              <input id={key} className="field" value={val(key)} onChange={(e) => setText({ ...text, [key]: e.target.value })} style={{ flex: 1 }} />
              <button type="button" className="mini ok" disabled={!val(key)} onClick={() => putSite(key, val(key), label)}>
                Save
              </button>
            </div>
          </div>
        ))}
        {(
          [
            ["brand.primary_color", "Primary colour (buttons, highlights)", "#f47b20"],
            ["brand.accent_color", "Accent colour", "#1f5fae"],
          ] as const
        ).map(([key, label, def]) => (
          <div key={key} style={{ marginBottom: 12 }}>
            <label className="mute" style={{ fontSize: 13 }} htmlFor={key}>
              {label}
            </label>
            <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
              <input id={key} type="color" value={val(key) || def} onChange={(e) => setText({ ...text, [key]: e.target.value })} />
              <button type="button" className="mini ok" onClick={() => putSite(key, val(key) || def, label)}>
                Save
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

/** A note when an image is not the banner shape (1840 x 690, 8:3): the slider fills the frame, so the rest is cut off. */
async function bannerShape(f: File): Promise<string> {
  if (!f.type.startsWith("image/")) return "";
  try {
    const bmp = await createImageBitmap(f);
    const { width: w, height: h } = bmp;
    bmp.close();
    return Math.abs(w / h - 8 / 3) / (8 / 3) > 0.1
      ? `This image is ${w} × ${h}; the banner frame is 1840 × 690, so the top and bottom are cut off. A 1840 × 690 image fits exactly.`
      : "";
  } catch {
    return "";
  }
}

function BannersTab() {
  const [rows, setRows] = useState<SlideRow[] | null>(null);
  const [alt, setAlt] = useState("");
  const [link, setLink] = useState("");
  const load = useCallback(() => {
    api<SlideRow[]>("/v1/admin/hero-slides")
      .then(setRows)
      .catch((e) => toast(e.message));
  }, []);
  useEffect(load, [load]);
  return (
    <div className="card">
      <h3>Home page banners</h3>
      <p className="mute" style={{ margin: "6px 0 14px" }}>Images 1840 × 690 (8:3) or short MP4 videos. They play in the slider at the top of the home page.</p>
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
        <input className="field" style={{ margin: 0, maxWidth: 260 }} placeholder="Description (for screen readers)" value={alt} onChange={(e) => setAlt(e.target.value)} />
        <input className="field" style={{ margin: 0, maxWidth: 260 }} placeholder="Link when clicked (optional, /path or https://)" value={link} onChange={(e) => setLink(e.target.value)} />
        <label className="btn g" style={{ margin: 0 }}>
          Add banner
          <input
            type="file"
            accept="image/png,image/jpeg,image/webp,video/mp4"
            hidden
            onChange={async (e) => {
              const f = e.target.files?.[0];
              e.target.value = "";
              if (!f) return;
              if (alt.trim().length < 2) return toast("Write a short description first");
              try {
                const shape = await bannerShape(f);
                const m = await uploadMedia(f, alt.trim());
                await api("/v1/admin/hero-slides", { method: "POST", json: { media_id: m.id, alt_text: alt.trim(), link_url: link.trim() || null } });
                toast(shape ? `Banner added and showing on the website. ${shape}` : "Banner added and showing on the website");
                setAlt("");
                setLink("");
                load();
              } catch (err) {
                toast(err instanceof Error ? err.message : "Could not add the banner");
              }
            }}
          />
        </label>
      </div>
      <div className="grid g3" style={{ marginTop: 16 }}>
        {rows?.map((r) => (
          <div className="card sm" key={r.id}>
            {r.media_url && <img src={full(r.media_url)} alt={r.alt_text} style={{ width: "100%", borderRadius: 10, aspectRatio: "8/3", objectFit: "cover" }} />}
            <p style={{ fontSize: 13, margin: "6px 0" }}>
              {r.alt_text} {r.is_active ? <span className="tag">On the website</span> : <span className="tag w">Hidden</span>}
            </p>
            <button
              type="button"
              className={"mini " + (r.is_active ? "no" : "ok")}
              onClick={() =>
                api(`/v1/admin/hero-slides/${r.id}`, { method: "PATCH", json: { is_active: !r.is_active } })
                  .then(() => {
                    toast(r.is_active ? "Banner hidden from the website" : "Banner is showing on the website again");
                    load();
                  })
                  .catch((e) => toast(e.message))
              }
            >
              {r.is_active ? "Hide from website" : "Show on website"}
            </button>
          </div>
        ))}
        {rows && !rows.length && <p className="mute">No banners yet; the website shows brand-colour banners until you add some.</p>}
      </div>
    </div>
  );
}

function SignatureTab({ settings, saved }: { settings: Setting[]; saved: (r: Partial<Setting> & { key: string }) => void }) {
  const [v, setV] = useState(0);
  const has = settings.find((s) => s.key === "brand.signature_key")?.is_set;
  return (
    <div className="grid g2">
      <div className="card">
        <h3>Signature on certificates</h3>
        <p className="mute" style={{ margin: "6px 0 14px" }}>
          A PNG or JPEG of the signature (transparent background best, up to 2 MB). It is stored privately, never shown on the website, and printed on
          certificates made from now on.
        </p>
        {has && <img src={`${API_URL}/v1/admin/settings/signature?v=${v}`} alt="Current signature" style={{ maxHeight: 80, display: "block", marginBottom: 10 }} />}
        <label className="btn g" style={{ margin: 0 }}>
          {has ? "Replace signature" : "Upload signature"}
          <input
            type="file"
            accept="image/png,image/jpeg"
            hidden
            onChange={async (e) => {
              const f = e.target.files?.[0];
              e.target.value = "";
              if (!f) return;
              const fd = new FormData();
              fd.append("file", f);
              try {
                await api("/v1/admin/settings/signature", { method: "POST", body: fd });
                saved({ key: "brand.signature_key", is_set: true });
                setV((x) => x + 1);
                toast("Signature saved");
              } catch (err) {
                toast(err instanceof Error ? err.message : "Upload failed");
              }
            }}
          />
        </label>
      </div>
      <div className="card">
        <h3>Signatory</h3>
        {settings
          .filter((s) => s.key === "brand.signatory_name" || s.key === "brand.signatory_title")
          .map((s) => (
            <Field key={s.key} s={s} onSaved={saved} />
          ))}
      </div>
    </div>
  );
}

const GROUP_TEXT: Record<string, [string, string]> = {
  sslcommerz: ["SSLCommerz online payments", "Your SSLCommerz store. Use mode sandbox with a test store until your live store is approved."],
  payments: ["Manual payments", "Numbers and bank details members pay to when they enter a transaction ID for finance to verify."],
  mail: ["Email sending", "The mail account the website sends from (account confirmations, password resets, receipts). From cPanel: Email Accounts, Connect Devices."],
  llm: [
    "AI assistant (Claude, OpenAI, Groq, Gemini)",
    "The chat assistant answers only from DCAB's own database: leadership, committees, membership types and fees, the member directory, how to apply, events, training, publications and partners. When this is on, a question its keywords miss is sent to the AI providers in the order below to work out which of those topics it is about; if it fits none, the AI writes a short answer (in English or Bangla) using only DCAB's own data, or says it does not know. If one provider fails the next one takes over. Only the question and DCAB's public data are sent; API keys are stored encrypted and never shown again.",
  ],
  whatsapp: [
    "WhatsApp support",
    "Members and staff see a WhatsApp support button in the website chat. Each number opens WhatsApp with a ready message (their name and member number). Write one number per line as Label: number, for example Membership: 01712345678. Up to 6 numbers; leave empty to hide the button.",
  ],
};

type LlmResult = { provider: string; label: string; model: string; ok: boolean; answer: string | null };

/** BE-16: asks every provider that has a key and lists each one's result. */
type BackupResult = { database_file: string; database_bytes: number; files_folder: string; files_copied: number };

/** BE-22: make a backup now (live database + uploaded files) and say where it was saved. */
function BackupTab() {
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<BackupResult | null>(null);
  const [error, setError] = useState("");
  const run = () => {
    setBusy(true);
    setError("");
    setResult(null);
    api<BackupResult>("/v1/admin/backup", { method: "POST" })
      .then((r) => {
        setResult(r);
        toast("Backup finished.");
      })
      .catch((e) => setError(e.message))
      .finally(() => setBusy(false));
  };
  const kb = (n: number) => (n >= 1024 * 1024 ? `${(n / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);
  return (
    <div className="card">
      <h3>Backup</h3>
      <p className="mute" style={{ margin: "6px 0 14px" }}>
        Makes a copy of the live database and of every uploaded file (photos, documents, pictures) on the server now. A backup is
        also made automatically every night. It can take up to a minute.
      </p>
      <button type="button" className="btn" onClick={run} disabled={busy}>
        {busy ? "Making the backup…" : "Back up now"}
      </button>
      {error && <p className="err" style={{ fontSize: 14, marginTop: 10 }}>{error}</p>}
      {result && (
        <div className="card sm" style={{ marginTop: 12 }}>
          <b>Backup finished.</b> It is saved on the server (cPanel File Manager):
          <div style={{ marginTop: 8, fontSize: 14 }}>
            Database ({kb(result.database_bytes)}):
            <br />
            <code style={{ wordBreak: "break-all" }}>{result.database_file}</code>
          </div>
          <div style={{ marginTop: 8, fontSize: 14 }}>
            Uploaded files ({result.files_copied} files):
            <br />
            <code style={{ wordBreak: "break-all" }}>{result.files_folder}</code>
          </div>
          <p className="mute" style={{ fontSize: 13, marginTop: 8 }}>
            These copies contain members&apos; personal details. If you download them, keep them somewhere safe.
          </p>
        </div>
      )}
    </div>
  );
}

function LlmTest() {
  const [busy, setBusy] = useState(false);
  const [results, setResults] = useState<LlmResult[] | null>(null);
  const [error, setError] = useState("");
  const test = () => {
    setBusy(true);
    setError("");
    api<{ model: string; answer: string; results: LlmResult[] }>("/v1/admin/settings/llm/test", { method: "POST" })
      .then((r) => setResults(r.results))
      .catch((e) => {
        setResults(null);
        setError(e.message);
      })
      .finally(() => setBusy(false));
  };
  return (
    <>
      <button type="button" className="btn ghost" onClick={test} disabled={busy}>
        {busy ? "Testing…" : "Test every provider with the saved keys"}
      </button>
      {error && <p className="err" style={{ fontSize: 14, marginTop: 8 }}>{error}</p>}
      {results && (
        <div className="card sm" style={{ marginTop: 10 }}>
          {results.map((r) => (
            <div key={r.provider} className="row" style={{ padding: "6px 0", gap: 8, alignItems: "flex-start" }}>
              <span>
                <b>{r.label}</b> <span className="mute">({r.model})</span>
                {r.answer && <><br /><span className="mute" style={{ fontSize: 13 }}>{r.answer}</span></>}
              </span>
              {r.ok ? <span className="tag">✓ Works</span> : <span className="tag w">Failed</span>}
            </div>
          ))}
        </div>
      )}
    </>
  );
}

function GroupCard({ group, settings, saved, extra }: { group: string; settings: Setting[]; saved: (r: Partial<Setting> & { key: string }) => void; extra?: React.ReactNode }) {
  const [title, help] = GROUP_TEXT[group];
  return (
    <div className="card">
      <h3>{title}</h3>
      <p className="mute" style={{ margin: "6px 0 14px" }}>
        {help}
      </p>
      {settings
        .filter((s) => s.group === group)
        .map((s) => (
          <Field key={s.key} s={s} onSaved={saved} />
        ))}
      {extra}
    </div>
  );
}

export function SettingsForm() {
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const [settings, setSettings] = useState<Setting[]>([]);
  const [site, setSite] = useState<Record<string, unknown>>({});
  const [tab, setTab] = useState<Tab>("Brand");
  const [error, setError] = useState("");

  const loadSite = useCallback(() => {
    api<SiteRow[]>("/v1/admin/site-settings")
      .then((rows) => setSite(Object.fromEntries(rows.map((r) => [r.key, r.value]))))
      .catch(() => null);
  }, []);
  useEffect(() => {
    getMe()
      .then(async (m) => {
        setMe(m);
        if (m?.role === "super_admin") setSettings(await api<Setting[]>("/v1/admin/settings"));
        if (m && can(m, "site_settings")) loadSite();
      })
      .catch((e) => setError(e.message));
  }, [loadSite]);

  if (error) return <div className="card">{error}</div>;
  if (me === undefined) return <div className="card">Loading…</div>;
  if (me === null)
    return (
      <div className="card">
        Please <a href="/staff?next=/admin/settings">sign in</a> as an admin.
      </div>
    );
  const tabs = tabsFor(me);
  if (!tabs.length) return <div className="card">You do not have access to the settings. A super admin can give you the Site settings permission.</div>;
  const current = tabs.includes(tab) ? tab : tabs[0];

  const saved = (r: Partial<Setting> & { key: string }) =>
    setSettings((all) => all.map((s) => (s.key === r.key ? { ...s, ...r, updated_at: new Date().toISOString(), updated_by: me.full_name } : s)));

  return (
    <>
      <div className="tabs">
        {tabs.map((t) => (
          <button key={t} type="button" className={"chip" + (t === current ? " on" : "")} onClick={() => setTab(t)}>
            {t}
          </button>
        ))}
      </div>
      {current === "Brand" && <BrandTab site={site} reload={loadSite} />}
      {current === "Home banners" && <BannersTab />}
      {current === "Home page" && <HomeTab key={JSON.stringify(site)} site={site} reload={loadSite} />}
      {current === "Contact and social" && <ContactTab key={JSON.stringify(site)} site={site} reload={loadSite} />}
      {current === "Signature" && <SignatureTab settings={settings} saved={saved} />}
      {current === "Backup" && <BackupTab />}
      {current === "Payments" && (
        <div className="grid g2">
          <GroupCard group="sslcommerz" settings={settings} saved={saved} />
          <GroupCard group="payments" settings={settings} saved={saved} />
        </div>
      )}
      {current === "Mail" && (
        <GroupCard
          group="mail"
          settings={settings}
          saved={saved}
          extra={
            <button
              type="button"
              className="btn ghost"
              onClick={() =>
                api<{ sent_to: string }>("/v1/admin/settings/mail/test", { method: "POST" })
                  .then((r) => toast(`Test email sent to ${r.sent_to}`))
                  .catch((e) => toast(e.message))
              }
            >
              Send a test email to me
            </button>
          }
        />
      )}
      {current === "AI assistant" && (
        <GroupCard
          group="llm"
          settings={settings}
          saved={saved}
          extra={
            <>
              <LlmTest />
              <p className="mute" style={{ fontSize: 13, marginTop: 10 }}>
                Keyword answers and unanswered questions: Admin portal, assistant (staff can add answers so fewer questions reach the AI providers).
              </p>
            </>
          }
        />
      )}
      {current === "AI assistant" && (
        <div style={{ marginTop: 16 }}>
          <GroupCard group="whatsapp" settings={settings} saved={saved} />
        </div>
      )}
    </>
  );
}
