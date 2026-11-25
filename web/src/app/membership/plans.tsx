"use client";

import { PLANS } from "@/lib/data";
import { demo, useDemo } from "@/lib/demo-store";

export function Plans() {
  const { plan } = useDemo();
  return (
    <div className="grid g3" id="pg">
      {PLANS.map((p, i) => (
        <button key={p.name} type="button" className="card plan" aria-pressed={i === plan} onClick={() => demo.set({ plan: i })}>
          <b>{p.name}</b>
          <div className="p">{p.fee}</div>
          <div className="mute" style={{ fontSize: 13 }}>
            {p.who}
          </div>
          <ul style={{ marginTop: 8 }}>
            {p.perks.map((x) => (
              <li key={x}>✓ {x}</li>
            ))}
          </ul>
        </button>
      ))}
    </div>
  );
}
