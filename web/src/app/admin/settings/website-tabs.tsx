"use client";

import { useState } from "react";
import { toast } from "@/components/toast";
import { API_URL, api } from "@/lib/api";

/** BE-20: Settings > Home page and Settings > Contact and social (site settings, admin and super admin). */

type Site = Record<string, unknown>;
type Benefit = { icon: string; title: string; text: string };
type Portal = { icon: string; title: string; subtitle: string; text: string; button: string; href: string };
type Sample = { show: boolean; name: string; member_no: string; category: string; status: string };
type Contact = { address?: string | null; email?: string | null; phone?: string | null };

const full = (u: string) => (u.startsWith("/") ? `${API_URL}${u}` : u);
const strOf = (v: unknown) => (typeof v === "string" ? v : "");
const listOf = <T,>(v: unknown, blank: T): T[] =>
  Array.isArray(v) ? v.map((x) => ({ ...blank, ...(x as object) }) as T) : [];

export async function putSite(key: string, value: unknown, label: string): Promise<boolean> {
  try {
    await api(`/v1/admin/site-settings/${key}`, { method: "PUT", json: { value } });
    toast(`${label} saved. The website shows it within about a minute.`);
    return true;
  } catch (e) {
    toast(e instanceof Error ? e.message : "Could not save");
    return false;
  }
}

async function upload(file: File, alt: string): Promise<string> {
  const fd = new FormData();
  fd.append("file", file);
  fd.append("alt_text", alt);
  const m = await api<{ id: string }>("/v1/admin/media", { method: "POST", body: fd });
  return `/v1/media/${m.id}`;
}

/** One picture setting: upload a new picture, or remove it (the section is then text only). */
function Picture({ k, label, help, site, reload }: { k: string; label: string; help: string; site: Site; reload: () => void }) {
  const v = strOf(site[k]);
  return (
    <div style={{ marginBottom: 16 }}>
      <b style={{ fontSize: 14 }}>{label}</b>
      <div className="row" style={{ gap: 10, marginTop: 6 }}>
        {v ? <img src={full(v)} alt={label} style={{ maxHeight: 90, maxWidth: 160, borderRadius: 8 }} /> : <span className="mute" style={{ fontSize: 13 }}>No picture (text only)</span>}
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
                if (await putSite(k, await upload(f, label), label)) reload();
              } catch (err) {
                toast(err instanceof Error ? err.message : "Upload failed");
              }
            }}
          />
        </label>
        {v && (
          <button type="button" className="mini no" onClick={async () => (await putSite(k, "", label)) && reload()}>
            Remove picture
          </button>
        )}
      </div>
      <small className="mute">{help}</small>
    </div>
  );
}

/** Editable rows of text fields with add, remove, move up. */
function Rows<T extends Record<string, string>>({
  rows,
  set,
  fields,
  blank,
  max,
}: {
  rows: T[];
  set: (r: T[]) => void;
  fields: [keyof T & string, string, number][];
  blank: T;
  max: number;
}) {
  const change = (i: number, k: keyof T, v: string) => set(rows.map((r, j) => (j === i ? { ...r, [k]: v } : r)));
  return (
    <>
      {rows.map((r, i) => (
        <div key={i} className="card sm" style={{ marginBottom: 10 }}>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            {fields.map(([k, label, len]) => (
              <input
                key={k}
                className="field"
                style={{ margin: 0, flex: k === "icon" ? "0 0 70px" : "1 1 180px" }}
                placeholder={label}
                aria-label={label}
                maxLength={len}
                value={r[k] || ""}
                onChange={(e) => change(i, k, e.target.value)}
              />
            ))}
          </div>
          <div style={{ display: "flex", gap: 8, marginTop: 8 }}>
            {i > 0 && (
              <button type="button" className="mini" onClick={() => set(rows.map((x, j) => (j === i - 1 ? rows[i] : j === i ? rows[i - 1] : x)))}>
                Move up
              </button>
            )}
            <button type="button" className="mini no" onClick={() => set(rows.filter((_, j) => j !== i))}>
              Remove
            </button>
          </div>
        </div>
      ))}
      {rows.length < max && (
        <button type="button" className="mini" onClick={() => set([...rows, { ...blank }])}>
          Add
        </button>
      )}
    </>
  );
}

const BENEFIT: Benefit = { icon: "", title: "", text: "" };
const PORTAL: Portal = { icon: "", title: "", subtitle: "", text: "", button: "", href: "" };
const SAMPLE: Sample = { show: true, name: "", member_no: "", category: "", status: "" };

export function HomeTab({ site, reload }: { site: Site; reload: () => void }) {
  // The parent remounts this tab (key) when the saved settings change, so state starts from them.
  const [benefits, setBenefits] = useState<Benefit[]>(() => listOf(site["home.member_benefits"], BENEFIT));
  const [badge, setBadge] = useState(() => {
    const b = Array.isArray(site["home.member_benefits_badge"]) ? (site["home.member_benefits_badge"] as string[]) : [];
    return [b[0] || "", b[1] || ""];
  });
  const [portals, setPortals] = useState<Portal[]>(() => listOf(site["home.portals"], PORTAL));
  const [sample, setSample] = useState<Sample>(() => {
    const s = site["home.sample_id_card"];
    return s && typeof s === "object" ? { ...SAMPLE, ...(s as Partial<Sample>) } : SAMPLE;
  });
  const save = async (key: string, value: unknown, label: string) => (await putSite(key, value, label)) && reload();
  return (
    <div className="grid g2">
      <div className="card">
        <h3>Member benefits</h3>
        <p className="mute" style={{ margin: "6px 0 14px" }}>The benefit list on the home page (up to 12). Icon is an emoji, for example 🎓.</p>
        <Rows rows={benefits} set={setBenefits} blank={BENEFIT} max={12} fields={[["icon", "Icon", 16], ["title", "Title", 80], ["text", "Short text", 200]]} />
        <div style={{ marginTop: 12 }}>
          <button type="button" className="btn g" onClick={() => {
            if (benefits.some((b) => !b.title.trim())) return toast("Every benefit needs a title");
            save("home.member_benefits", benefits, "Member benefits");
          }}>
            Save benefits
          </button>
        </div>
        <h3 style={{ marginTop: 22 }}>Picture and badge</h3>
        <Picture k="home.member_benefits_image" label="Member benefits picture" help="Shown beside the benefits (8:9, for example 800 × 900). Without a picture the section is text only." site={site} reload={reload} />
        <label className="mute" style={{ fontSize: 13 }}>Badge on the picture (2 short lines)</label>
        {[0, 1].map((i) => (
          <input key={i} className="field" maxLength={60} placeholder={`Line ${i + 1}`} value={badge[i]} onChange={(e) => setBadge(badge.map((x, j) => (j === i ? e.target.value : x)))} />
        ))}
        <button type="button" className="mini ok" onClick={() => save("home.member_benefits_badge", badge.map((x) => x.trim()).filter(Boolean), "Badge")}>
          Save badge
        </button>
      </div>
      <div className="card">
        <h3>Our Portal cards</h3>
        <p className="mute" style={{ margin: "6px 0 14px" }}>The cards at the bottom of every page (up to 6). Link is a page like /apply or an https:// address.</p>
        <Rows
          rows={portals}
          set={setPortals}
          blank={PORTAL}
          max={6}
          fields={[["icon", "Icon", 16], ["title", "Title", 80], ["subtitle", "Subtitle", 120], ["text", "Text", 300], ["button", "Button text", 40], ["href", "Link", 300]]}
        />
        <div style={{ marginTop: 12 }}>
          <button type="button" className="btn g" onClick={() => {
            if (portals.some((p) => !p.title.trim())) return toast("Every card needs a title");
            if (portals.some((p) => p.href && !/^(\/\S*|https:\/\/\S+)$/.test(p.href.trim()))) return toast("A link must start with / or https://");
            save("home.portals", portals.map((p) => ({ ...p, href: p.href.trim() })), "Portal cards");
          }}>
            Save cards
          </button>
        </div>
        <h3 style={{ marginTop: 22 }}>Portal picture</h3>
        <Picture k="home.portal_image" label="Portal picture" help="Shown before the cards. Without a picture only the cards show." site={site} reload={reload} />
        <h3 style={{ marginTop: 22 }}>Sample digital ID card</h3>
        <p className="mute" style={{ margin: "6px 0 10px" }}>The example card on the home page for visitors who are not signed in. Members always see their own card. Empty fields use the default text.</p>
        <label style={{ display: "flex", gap: 8, alignItems: "center", marginBottom: 8 }}>
          <input type="checkbox" checked={sample.show} onChange={(e) => setSample({ ...sample, show: e.target.checked })} />
          Show the sample card to visitors
        </label>
        {(
          [
            ["name", "Name (default: Your name)", 80],
            ["member_no", "Member ID (default: DCAB-2026-00001)", 40],
            ["category", "Category (default: Your category)", 80],
            ["status", "Label (default: Sample digital ID)", 40],
          ] as const
        ).map(([k, label, len]) => (
          <input key={k} className="field" placeholder={label} aria-label={label} maxLength={len} value={sample[k]} onChange={(e) => setSample({ ...sample, [k]: e.target.value })} />
        ))}
        <button type="button" className="mini ok" onClick={() => save("home.sample_id_card", { ...sample, name: sample.name.trim(), member_no: sample.member_no.trim(), category: sample.category.trim(), status: sample.status.trim() }, "Sample ID card")}>
          Save sample card
        </button>
      </div>
    </div>
  );
}

const SOCIAL: [string, string][] = [
  ["linkedin", "LinkedIn page"],
  ["facebook", "Facebook page"],
  ["youtube", "YouTube channel"],
  ["x", "X (Twitter) profile"],
];

export function ContactTab({ site, reload }: { site: Site; reload: () => void }) {
  const [c, setC] = useState(() => {
    const block = (site.contact as Contact) || {};
    return {
      address: strOf(site["contact.address"]) || block.address || "",
      email: strOf(site["contact.email"]) || block.email || "",
      phone: strOf(site["contact.phone"]) || block.phone || "",
      hours: strOf(site["contact.office_hours"]),
      map: strOf(site["contact.map_url"]),
    };
  });
  const [social, setSocial] = useState<Record<string, string>>(() => ({ ...((site.social as Record<string, string>) || {}) }));
  const saveContact = async () => {
    const ok =
      (await putSite("contact", { address: c.address.trim() || null, email: c.email.trim() || null, phone: c.phone.trim() || null }, "Contact details")) &&
      // the /contact page reads these first, so keep them in step with the block above
      (site["contact.address"] === undefined || (await putSite("contact.address", c.address.trim(), "Address"))) &&
      (site["contact.email"] === undefined || (await putSite("contact.email", c.email.trim(), "Email"))) &&
      (site["contact.phone"] === undefined || (await putSite("contact.phone", c.phone.trim(), "Phone"))) &&
      (await putSite("contact.office_hours", c.hours.trim(), "Office hours")) &&
      (await putSite("contact.map_url", c.map.trim(), "Map"));
    if (ok) reload();
  };
  const saveSocial = async () => {
    const clean: Record<string, string> = Object.fromEntries(Object.entries(social).map(([k, v]) => [k, v.trim()]).filter(([, v]) => v));
    if (Object.values(clean).some((v) => !v.startsWith("https://"))) return toast("Each link must start with https://");
    if (await putSite("social", clean, "Social links")) reload();
  };
  const field = (k: keyof typeof c, label: string, extra: Record<string, unknown> = {}) => (
    <div style={{ marginBottom: 10 }}>
      <label className="mute" style={{ fontSize: 13 }} htmlFor={`c-${k}`}>
        {label}
      </label>
      <input id={`c-${k}`} className="field" value={c[k]} onChange={(e) => setC({ ...c, [k]: e.target.value })} {...extra} />
    </div>
  );
  return (
    <div className="grid g2">
      <div className="card">
        <h3>Contact details</h3>
        <p className="mute" style={{ margin: "6px 0 14px" }}>Shown in the footer of every page and on the Contact page.</p>
        {field("address", "Address", { maxLength: 300 })}
        {field("email", "Email", { type: "email", maxLength: 254 })}
        {field("phone", "Phone (for example 01712-345678)", { maxLength: 20 })}
        {field("hours", "Office hours (for example Sun-Thu, 10am-6pm)", { maxLength: 300 })}
        {field("map", "Map embed address (Google Maps > Share > Embed a map, the https:// link inside src)", { maxLength: 490 })}
        <button type="button" className="btn g" onClick={saveContact}>
          Save contact details
        </button>
      </div>
      <div className="card">
        <h3>Social media links</h3>
        <p className="mute" style={{ margin: "6px 0 14px" }}>Shown in the footer and on the About page. Leave empty to hide (LinkedIn and Facebook then use DCAB&apos;s current pages).</p>
        {SOCIAL.map(([k, label]) => (
          <div key={k} style={{ marginBottom: 10 }}>
            <label className="mute" style={{ fontSize: 13 }} htmlFor={`s-${k}`}>
              {label}
            </label>
            <input id={`s-${k}`} className="field" placeholder="https://" value={social[k] || ""} onChange={(e) => setSocial({ ...social, [k]: e.target.value })} />
          </div>
        ))}
        <button type="button" className="btn g" onClick={saveSocial}>
          Save social links
        </button>
      </div>
    </div>
  );
}
