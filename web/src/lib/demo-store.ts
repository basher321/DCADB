"use client";

// In-browser demo state shared by Apply → Admin approval → Directory (as in the prototype).
// Temporary: this is replaced by the DCAB API (api.dcaban.org) as each feature is built.
import { useSyncExternalStore } from "react";
import { MEMBER_COUNTS, PEOPLE, type Person } from "./data";

export type Application = { name: string; plan: string; docs: string; payment: string; profession?: string; city?: string };

type State = {
  people: Person[];
  counts: typeof MEMBER_COUNTS;
  apps: Application[];
  logs: string[];
  plan: number;
};

let state: State = {
  people: [...PEOPLE],
  counts: { ...MEMBER_COUNTS },
  apps: [
    { name: "Rahim Uddin", plan: "Professional", docs: "3 of 3 documents", payment: "Payment verified" },
    { name: "Nusrat Jahan", plan: "Student", docs: "2 of 3 documents", payment: "Payment pending" },
    { name: "Imran Hossain", plan: "Life member", docs: "3 of 3 documents", payment: "Payment verified" },
  ],
  logs: ["Admin Karim approved 2 renewals · 10 min ago", "Finance report exported · 1 hour ago", "Committee member added · yesterday"],
  plan: 1,
};

const subs = new Set<() => void>();
const emit = () => subs.forEach((f) => f());

export const demo = {
  get: () => state,
  set(patch: Partial<State>) {
    state = { ...state, ...patch };
    emit();
  },
  submit(a: Application) {
    demo.set({ apps: [...state.apps, a], logs: [`New application: ${a.name} (${a.plan}) · just now`, ...state.logs] });
  },
  decide(i: number, ok: boolean) {
    const a = state.apps[i];
    const apps = state.apps.filter((_, k) => k !== i);
    const patch: Partial<State> = { apps, logs: [`${ok ? "Approved" : "Rejected"} ${a.name} · just now`, ...state.logs] };
    if (ok) {
      const key = a.plan === "Life member" ? "life" : a.plan === "Professional" ? "pro" : "gen";
      patch.people = [...state.people, { name: a.name, profession: a.profession || "Member", city: a.city || "—" }];
      patch.counts = { ...state.counts, [key]: state.counts[key] + 1 };
    }
    demo.set(patch);
    return a;
  },
};

export function useDemo() {
  return useSyncExternalStore(
    (f) => {
      subs.add(f);
      return () => subs.delete(f);
    },
    demo.get,
    demo.get,
  );
}
