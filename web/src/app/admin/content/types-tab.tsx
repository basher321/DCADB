"use client";

import { useState } from "react";
import { toast } from "@/components/toast";
import { api } from "@/lib/api";
import { F, Mini, Row, StatusTag, fail, toPoisha, toTaka, useList } from "./kit";

type Cat = {
  id: string; code: string; name: string; description: string | null; eligibility_note: string | null;
  applicant_type: "individual" | "organization"; fee_poisha: number; fee_display: string; billing_period: "annual" | "one_time";
  validity_months: number | null; required_document_kinds: string[]; benefits: string[]; has_voting_rights: boolean;
  committee_eligible: boolean; is_active: boolean; payment_required: boolean; sort_order: number;
};
const DOCS: [string, string][] = [
  ["photo", "Photo"], ["national_id", "National ID"], ["passport", "Passport"], ["student_id", "Student ID"],
  ["employment_proof", "Employment proof"], ["academic_certificate", "Academic certificate"], ["trade_license", "Trade license"],
  ["recommendation_letter", "Recommendation letter"], ["other", "Other"],
];

/** Internal code (letters and _ only, unique): from the name plus 4 random letters, e.g. corporate_kqzt. */
const newCode = (name: string) =>
  `${(name.toLowerCase().replace(/[^a-z]+/g, "_").replace(/^_+|_+$/g, "") || "type").slice(0, 34)}_${Array.from({ length: 4 }, () => String.fromCharCode(97 + Math.floor(Math.random() * 26))).join("")}`.replace(/^[^a-z]/, "t");

function CatForm({ c, onDone, onCancel }: { c: Cat | null; onDone: () => void; onCancel?: () => void }) {
  const [v, setV] = useState({
    name: c?.name || "", code: c?.code || "", fee: toTaka(c?.fee_poisha), billing: c?.billing_period || "annual",
    validity: String(c?.validity_months ?? 12), description: c?.description || "", eligibility: c?.eligibility_note || "",
    benefits: (c?.benefits || []).join("\n"), docs: c?.required_document_kinds || ["photo", "national_id"],
    applicant: c?.applicant_type || "individual", voting: c?.has_voting_rights || false, committee: c?.committee_eligible || false,
    order: String(c?.sort_order ?? 10), payment: c?.payment_required ?? true,
  });
  const [busy, setBusy] = useState(false);
  const s = (k: keyof typeof v) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setV({ ...v, [k]: e.target.value });
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const fee = toPoisha(v.fee);
    if (fee === null || Number.isNaN(fee) || fee < 0) return toast("Enter the fee in taka");
    const body = {
      name: v.name.trim(), fee_poisha: fee, billing_period: v.billing,
      validity_months: v.billing === "annual" ? Number(v.validity) || 12 : null,
      description: v.description.trim() || null, eligibility_note: v.eligibility.trim() || null,
      benefits: v.benefits.split("\n").map((b) => b.trim()).filter(Boolean), required_document_kinds: v.docs,
      applicant_type: v.applicant, has_voting_rights: v.voting, committee_eligible: v.committee, sort_order: Number(v.order) || 0,
      payment_required: v.payment,
    };
    setBusy(true);
    try {
      if (c) await api(`/v1/admin/membership-categories/${c.id}`, { method: "PATCH", json: body });
      else await api("/v1/admin/membership-categories", { method: "POST", json: { ...body, code: v.code.trim() || newCode(v.name) } });
      toast(c ? `${body.name} saved` : `${body.name} added`);
      onDone();
    } catch (err) {
      fail(err, "Could not save");
    } finally {
      setBusy(false);
    }
  };
  return (
    <form onSubmit={submit}>
      <div className="grid g3">
        <F label="Name, e.g. Professional"><input className="field" required minLength={2} maxLength={80} value={v.name} onChange={s("name")} /></F>
        <F label="Fee (taka)"><input className="field" required type="number" min={0} step="0.01" value={v.fee} onChange={s("fee")} /></F>
        <F label="Billing">
          <select className="field" value={v.billing} onChange={s("billing")}>
            <option value="annual">Yearly</option>
            <option value="one_time">One time</option>
          </select>
        </F>
        {v.billing === "annual" && <F label="Valid for (months)"><input className="field" type="number" min={1} max={120} value={v.validity} onChange={s("validity")} /></F>}
        <F label="Applicant">
          <select className="field" value={v.applicant} onChange={s("applicant")}>
            <option value="individual">Individual</option>
            <option value="organization">Organization</option>
          </select>
        </F>
        <F label="Order on the page (small first)"><input className="field" type="number" min={0} max={10000} value={v.order} onChange={s("order")} /></F>
      </div>
      <F label="Description"><textarea className="field" rows={2} maxLength={1000} value={v.description} onChange={s("description")} /></F>
      <F label="Who can apply (eligibility, shown on the card)"><input className="field" maxLength={300} value={v.eligibility} onChange={s("eligibility")} /></F>
      <F label="Benefits (one per line)"><textarea className="field" rows={4} value={v.benefits} onChange={s("benefits")} /></F>
      <div className="mute" style={{ fontSize: 13, margin: "6px 0" }}>Documents the applicant must upload</div>
      <div className="chips">
        {DOCS.map(([k, l]) => (
          <label key={k} className="chip" style={{ cursor: "pointer" }}>
            <input type="checkbox" checked={v.docs.includes(k)} onChange={(e) => setV({ ...v, docs: e.target.checked ? [...v.docs, k] : v.docs.filter((d) => d !== k) })} /> {l}
          </label>
        ))}
      </div>
      <label style={{ marginRight: 16 }}><input type="checkbox" checked={v.voting} onChange={(e) => setV({ ...v, voting: e.target.checked })} /> Voting rights</label>
      <label style={{ marginRight: 16 }}><input type="checkbox" checked={v.committee} onChange={(e) => setV({ ...v, committee: e.target.checked })} /> Can join committees</label>
      <label><input type="checkbox" checked={v.payment} onChange={(e) => setV({ ...v, payment: e.target.checked })} /> Payment needed to register (untick for free registration; the fee is kept)</label>
      <p style={{ display: "flex", gap: 8, marginTop: 12 }}>
        <button className="btn" disabled={busy}>{busy ? "Saving…" : c ? "Save changes" : "Add membership type"}</button>
        {onCancel && <button type="button" className="btn ghost" onClick={onCancel}>Cancel</button>}
      </p>
    </form>
  );
}

export function TypesTab() {
  const [rows, reload] = useList<Cat>("/v1/admin/membership-categories");
  const [edit, setEdit] = useState<string | null>(null);
  const toggle = (c: Cat) =>
    api(`/v1/admin/membership-categories/${c.id}`, { method: "PATCH", json: { is_active: !c.is_active } })
      .then(() => {
        toast(c.is_active ? `${c.name} hidden from the website` : `${c.name} is on the website`);
        reload();
      })
      .catch((e) => fail(e, "Could not change"));
  const togglePayment = (c: Cat) =>
    api(`/v1/admin/membership-categories/${c.id}`, { method: "PATCH", json: { payment_required: !c.payment_required } })
      .then(() => {
        toast(c.payment_required ? `${c.name}: registration is now free` : `${c.name}: registration now needs payment`);
        reload();
      })
      .catch((e) => fail(e, "Could not change"));
  return (
    <>
      <div className="card" style={{ marginBottom: 16 }}>
        <h3>Add a membership type</h3>
        <p className="mute" style={{ fontSize: 14 }}>Shown on Membership → Types and fees and offered in Apply online. A changed fee applies to new applications and renewals. Each type can ask for payment or be free to register.</p>
        <CatForm key={rows?.length ?? 0} c={null} onDone={reload} />
      </div>
      <div className="card">
        <h3>Membership types</h3>
        {rows?.map((c) =>
          edit === c.id ? (
            <div key={c.id} className="card sm" style={{ margin: "10px 0" }}>
              <CatForm c={c} onDone={() => { setEdit(null); reload(); }} onCancel={() => setEdit(null)} />
            </div>
          ) : (
            <Row key={c.id} title={`${c.name} · ${c.fee_display}`} tag={<StatusTag s={c.is_active ? "active" : "hidden"} />}
              sub={`${c.billing_period === "annual" ? `Yearly, ${c.validity_months} months` : "One time"} · ${c.benefits.length} benefits`}>
              <Mini onClick={() => setEdit(c.id)}>Edit</Mini>
              <Mini onClick={() => togglePayment(c)}>{c.payment_required ? "Make registration free" : "Ask for payment"}</Mini>
              <Mini kind={c.is_active ? "no" : "ok"} onClick={() => toggle(c)}>{c.is_active ? "Hide from website" : "Show on website"}</Mini>
            </Row>
          ),
        )}
      </div>
    </>
  );
}
