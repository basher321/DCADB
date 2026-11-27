import Link from "next/link";
import type { Category } from "@/lib/live";

export function Plans({ categories }: { categories: Category[] }) {
  return (
    <div className="grid g3" id="pg">
      {categories.map((p) => (
        <Link key={p.code} href={`/apply?category=${p.code}`} className="card plan">
          <b>{p.name}</b>
          <div className="p">{p.fee_display}</div>
          <div className="mute" style={{ fontSize: 13 }}>
            {p.billing === "one_time" ? "One-time payment" : "Per year"}
            {p.eligibility_note ? ` · ${p.eligibility_note}` : ""}
          </div>
          {p.description && (
            <p className="mute" style={{ fontSize: 14, marginTop: 6 }}>
              {p.description}
            </p>
          )}
          <ul style={{ marginTop: 8 }}>
            {p.benefits.map((x) => (
              <li key={String(x)}>✓ {String(x)}</li>
            ))}
            {p.has_voting_rights && <li>✓ Voting rights</li>}
          </ul>
        </Link>
      ))}
    </div>
  );
}
