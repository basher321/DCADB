import Link from "next/link";
import { ORGS } from "@/lib/data";
import { PageHead } from "./sections";

/** Partner organization page (CAB / BITPFC). Empty fields are hidden. */
export function OrgPage({ k }: { k: keyof typeof ORGS }) {
  const o = ORGS[k];
  return (
    <>
      <PageHead title={o.name} sub="Partner organization of DCAB" />
      <div className="org">
        <div className="org-l" style={{ background: o.bg }}>
          {o.img ? <img src={o.img} alt={o.name} /> : <span aria-hidden="true">{o.icon}</span>}
        </div>
        <div className="org-r">
          <h2>{o.name}</h2>
          <p>{o.short}</p>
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
