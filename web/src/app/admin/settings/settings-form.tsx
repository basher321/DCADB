"use client";

import { useEffect, useState } from "react";
import { toast } from "@/components/toast";
import { api, getMe, type Me } from "@/lib/api";

type Setting = {
  key: string;
  label: string;
  group: "mail" | "sslcommerz" | "payments";
  secret: boolean;
  is_set: boolean;
  value: string | null;
  updated_at: string | null;
  updated_by: string | null;
};

const GROUPS: [Setting["group"], string, string][] = [
  ["mail", "Email sending", "The mail account the website sends from (account confirmations, password resets, receipts). From cPanel: Email Accounts, Connect Devices."],
  ["sslcommerz", "SSLCommerz online payments", "Your SSLCommerz store. Use mode sandbox with a test store until your live store is approved."],
  ["payments", "Manual payments", "Numbers and bank details members pay to when they enter a transaction ID for finance to verify."],
];

function Field({ s, onSaved }: { s: Setting; onSaved: (s: Partial<Setting> & { key: string }) => void }) {
  const [value, setValue] = useState(s.secret ? "" : s.value ?? "");
  const [busy, setBusy] = useState(false);
  const save = async (v: string | null) => {
    setBusy(true);
    try {
      const r = await api<{ key: string; is_set: boolean; value: string | null }>(`/v1/admin/settings/${s.key}`, {
        method: "PUT",
        json: { value: v },
      });
      onSaved(r);
      if (s.secret) setValue("");
      else setValue(r.value ?? "");
      toast(v ? `${s.label} saved` : `${s.label} cleared`);
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not save");
    } finally {
      setBusy(false);
    }
  };
  const multi = s.key === "payments.bank_details";
  return (
    <div style={{ marginBottom: 14 }}>
      <label className="mute" htmlFor={s.key} style={{ display: "block", fontSize: 13 }}>
        {s.label} {s.is_set ? <span className="tag">set</span> : <span className="tag w">not set</span>}
      </label>
      <div style={{ display: "flex", gap: 8, alignItems: "flex-start" }}>
        {multi ? (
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
        <button type="button" className="mini ok" disabled={busy || (s.secret && !value)} onClick={() => save(value)}>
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

export function SettingsForm() {
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const [settings, setSettings] = useState<Setting[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    getMe()
      .then(async (m) => {
        setMe(m);
        if (m?.role === "super_admin") setSettings(await api<Setting[]>("/v1/admin/settings"));
      })
      .catch((e) => setError(e.message));
  }, []);

  if (error) return <div className="card">{error}</div>;
  if (me === undefined) return <div className="card">Loading…</div>;
  if (me === null)
    return (
      <div className="card">
        Please <a href="/login?next=/admin/settings">sign in</a> as a super admin.
      </div>
    );
  if (me.role !== "super_admin") return <div className="card">Only a super admin can change these settings.</div>;

  const saved = (r: Partial<Setting> & { key: string }) =>
    setSettings((all) => all.map((s) => (s.key === r.key ? { ...s, ...r, updated_at: new Date().toISOString(), updated_by: me.full_name } : s)));

  return (
    <div className="grid g2">
      {GROUPS.map(([g, title, help]) => (
        <div className="card" key={g}>
          <h3>{title}</h3>
          <p className="mute" style={{ margin: "6px 0 14px" }}>{help}</p>
          {settings.filter((s) => s.group === g).map((s) => (
            <Field key={s.key} s={s} onSaved={saved} />
          ))}
          {g === "mail" && (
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
          )}
        </div>
      ))}
    </div>
  );
}
