import Link from "next/link";
import { ORGS } from "@/lib/data";
import { abs, getPartnerOrg, getSettings, str } from "@/lib/live";
import { PageHead } from "./sections";

const BG: Record<string, string> = {
  navy: "linear-gradient(135deg,#1c2f66,#2d6ab0)",
  green: "linear-gradient(135deg,#0f4d44,#3aa38f)",
  teal: "linear-gradient(135deg,#0f4d44,#3aa38f)",
  amber: "linear-gradient(135deg,#8a4b12,#f0a73a)",
};

/** Partner organization page (CAB / BITPFC) from the API; empty fields are hidden. */
export async function OrgPage({ k }: { k: keyof typeof ORGS }) {
  const [api, settings] = await Promise.all([getPartnerOrg(k), getSettings()]);
  // Logo set on the Settings page (Brand tab) replaces the placeholder picture.
  const logo = abs(str(settings, `brand.${k}_logo_url`)) || undefined;
  const local = ORGS[k];
  const o = api
    ? {
        name: api.name,
        icon: api.icon || local.icon,
        bg: BG[api.accent] || local.bg,
        img: abs(api.image_url) || undefined,
        short: api.short_text,
        facts: (api.facts as { label?: string; value?: string }[]).map((f) => [f.label || "", f.value || ""] as [string, string]),
        url: api.website_url || undefined,
      }
    : local;
  return (
    <>
      <PageHead title={o.name} sub="Partner organization of DCAB" />
      <div className="org">
        <div className="org-l" style={{ background: o.bg }}>
          {logo ? (
            <img className="org-logo" src={logo} alt={`${o.name} logo`} />
          ) : o.img ? (
            <img src={o.img} alt={o.name} />
          ) : (
            <span aria-hidden="true">{o.icon}</span>
          )}
        </div>
        <div className="org-r">
          <h2>{o.name}</h2>
          <p style={{ whiteSpace: "pre-line" }}>{o.short}</p>
          {o.facts.length > 0 && (
            <div className="org-f">
              {o.facts.map(([label, value]) => (
                <div key={label}>
                  <b>{label}</b>
                  <span>{value}</span>
                </div>
              ))}
            </div>
          )}
          {o.url && (
            <>
              <a className="btn g" href={o.url} target="_blank" rel="noopener">
                Visit website
              </a>{" "}
            </>
          )}
          <Link className="btn ghost" href="/">
            Back to home
          </Link>
        </div>
      </div>
    </>
  );
}
