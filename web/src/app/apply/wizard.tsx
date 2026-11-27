"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { PayButton } from "@/components/actions";
import { toast } from "@/components/toast";
import { ApiError, api, getMe, queryParam, type Me } from "@/lib/api";

const STEPS = ["Create account", "Application form", "Upload documents", "Eligibility check", "Payment", "Review"];
const DIVISIONS = ["dhaka", "chattogram", "rajshahi", "khulna", "barishal", "sylhet", "rangpur", "mymensingh"];
const DOC_KINDS: [string, string][] = [
  ["photo", "Photo"],
  ["national_id", "National ID"],
  ["passport", "Passport"],
  ["student_id", "Student ID"],
  ["employment_proof", "Employment proof"],
  ["academic_certificate", "Academic certificate"],
  ["trade_license", "Trade licence"],
  ["recommendation_letter", "Recommendation letter"],
  ["other", "Other"],
];

type Category = { code: string; name: string; fee_display: string; eligibility_note: string | null };
type Doc = { id: string; kind: string; original_filename: string; status: string; review_note: string | null };
type App = {
  id: string; application_no: string; status: string; category_code: string; category_name: string; full_name: string;
  profession: string | null; organization: string | null; designation: string | null; city: string | null; division: string | null;
  experience_years: number | null; education: string | null; fee_display: string; eligibility_result: string | null;
  correction_note: string | null; decision_note: string | null; documents: Doc[];
  invoice: { invoice_no: string; total_poisha: number; status: string } | null;
};

const EDITABLE = ["draft", "correction_requested"];

function stepFor(a: App | null): number {
  if (!a) return 1;
  if (EDITABLE.includes(a.status)) return 1;
  if (a.status === "submitted" || a.status === "eligibility_failed") return 3;
  if (a.status === "payment_pending") return 4;
  return 5;
}

export function ApplyWizard() {
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const [cats, setCats] = useState<Category[]>([]);
  const [app, setApp] = useState<App | null>(null);
  const [st, setSt] = useState(0);
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState({
    category_code: "", full_name: "", profession: "", organization: "", designation: "", city: "", division: "", experience_years: "", education: "",
  });
  const [docKind, setDocKind] = useState("photo");
  const [invoiceId, setInvoiceId] = useState<string | null>(null);

  const load = useCallback(async () => {
    const m = await getMe().catch(() => null);
    setMe(m);
    const c = await api<Category[]>("/v1/membership/categories").catch(() => []);
    setCats(c);
    if (!m) return setSt(0);
    let a: App | null = null;
    try {
      a = await api<App>("/v1/applications/mine");
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 404)) toast(e instanceof Error ? e.message : "Could not load");
    }
    setApp(a);
    setForm({
      category_code: a?.category_code || queryParam("category") || c[0]?.code || "",
      full_name: a?.full_name || m.full_name,
      profession: a?.profession || "",
      organization: a?.organization || "",
      designation: a?.designation || "",
      city: a?.city || "",
      division: a?.division || "",
      experience_years: a?.experience_years != null ? String(a.experience_years) : "",
      education: a?.education || "",
    });
    setSt(stepFor(a));
    if (a?.invoice?.status === "open") {
      const inv = await api<{ id: string; invoice_no: string }[]>("/v1/me/invoices").catch(() => []);
      setInvoiceId(inv.find((i) => i.invoice_no === a!.invoice!.invoice_no)?.id || null);
    }
  }, []);
  useEffect(() => {
    // load() awaits the API before it sets any state
    // eslint-disable-next-line react-hooks/set-state-in-effect
    load();
  }, [load]);

  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    try {
      await fn();
    } catch (e) {
      toast(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setForm({ ...form, [k]: e.target.value });

  const saveForm = () =>
    run(async () => {
      if (!form.full_name.trim()) throw new Error("Please enter your full name");
      const body = {
        ...Object.fromEntries(Object.entries(form).map(([k, v]) => [k, v.trim() || null])),
        experience_years: form.experience_years ? Number(form.experience_years) : null,
      };
      const a = app
        ? await api<App>(`/v1/applications/${app.id}`, { method: "PATCH", json: body })
        : await api<App>("/v1/applications", { method: "POST", json: body });
      setApp(a);
      toast("Application saved");
      setSt(2);
    });

  const upload = (file: File) =>
    run(async () => {
      if (!app) throw new Error("Save the application form first");
      const fd = new FormData();
      fd.append("doc_type", docKind);
      fd.append("file", file);
      const doc = await api<Doc>(`/v1/applications/${app.id}/documents`, { method: "POST", body: fd });
      setApp({ ...app, documents: [...app.documents, doc] });
      toast(`${file.name} uploaded`);
    });

  const submit = () =>
    run(async () => {
      if (!app) return;
      const a = await api<App>(`/v1/applications/${app.id}/submit`, { method: "POST" });
      setApp(a);
      toast(a.status === "eligibility_failed" ? "Eligibility check did not pass" : "Application submitted");
      await load();
    });

  const cat = cats.find((c) => c.code === form.category_code);
  const editable = !app || EDITABLE.includes(app.status);

  const body = [
    me ? (
      <p>
        Signed in as <b>{me.full_name}</b> ({me.email}). Continue to the application form.
      </p>
    ) : (
      <>
        <p>Create an account (or sign in) first. We email you a link to confirm your address.</p>
        <p style={{ marginTop: 12 }}>
          <Link className="btn g" href="/register?next=/apply">
            Create an account
          </Link>{" "}
          <Link className="btn ghost" href="/login?next=/apply">
            Sign in
          </Link>
        </p>
      </>
    ),
    <>
      {app?.correction_note && <p className="tag w">Correction requested: {app.correction_note}</p>}
      <label className="mute" htmlFor="apc">
        Membership category
      </label>
      <select className="field" id="apc" value={form.category_code} onChange={set("category_code")} disabled={!editable}>
        {cats.map((x) => (
          <option key={x.code} value={x.code}>
            {x.name} · {x.fee_display}
          </option>
        ))}
      </select>
      <input className="field" placeholder="Full name" aria-label="Full name" value={form.full_name} onChange={set("full_name")} disabled={!editable} />
      <input className="field" placeholder="Profession" aria-label="Profession" value={form.profession} onChange={set("profession")} disabled={!editable} />
      <input className="field" placeholder="Organization or institution" aria-label="Organization" value={form.organization} onChange={set("organization")} disabled={!editable} />
      <input className="field" placeholder="Designation" aria-label="Designation" value={form.designation} onChange={set("designation")} disabled={!editable} />
      <input className="field" placeholder="City" aria-label="City" value={form.city} onChange={set("city")} disabled={!editable} />
      <select className="field" aria-label="Division" value={form.division} onChange={set("division")} disabled={!editable}>
        <option value="">Division</option>
        {DIVISIONS.map((x) => (
          <option key={x} value={x}>
            {x[0].toUpperCase() + x.slice(1)}
          </option>
        ))}
      </select>
      <input className="field" type="number" min={0} max={60} placeholder="Years of experience" aria-label="Years of experience" value={form.experience_years} onChange={set("experience_years")} disabled={!editable} />
      <input className="field" placeholder="Highest education" aria-label="Education" value={form.education} onChange={set("education")} disabled={!editable} />
      {cat?.eligibility_note && <p className="mute">{cat.eligibility_note}</p>}
      <p className="mute">Your profile is shown on the website only after admin approval.</p>
    </>,
    <>
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
        <select className="field" style={{ maxWidth: 260, margin: 0 }} value={docKind} onChange={(e) => setDocKind(e.target.value)} aria-label="Document type" disabled={!editable}>
          {DOC_KINDS.map(([k, l]) => (
            <option key={k} value={k}>
              {l}
            </option>
          ))}
        </select>
        <label className="btn ghost" style={{ margin: 0 }}>
          Choose file
          <input
            type="file"
            accept="application/pdf,image/jpeg,image/png"
            hidden
            disabled={!editable || busy}
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) upload(f);
              e.target.value = "";
            }}
          />
        </label>
      </div>
      <p className="mute" style={{ fontSize: 13 }}>PDF, JPG or PNG · up to 5 MB each. Add the photo and ID your category asks for.</p>
      <div className="card sm" style={{ marginTop: 10 }}>
        {app?.documents.length ? (
          app.documents.map((x) => (
            <div key={x.id} className="row" style={{ padding: "6px 0" }}>
              <span>
                {DOC_KINDS.find((k) => k[0] === x.kind)?.[1] || x.kind}: {x.original_filename}
              </span>
              <span className="mute">{x.status}</span>
            </div>
          ))
        ) : (
          <span className="mute">No documents yet.</span>
        )}
      </div>
    </>,
    app && ["submitted", "eligibility_failed"].includes(app.status) ? (
      <p>
        {app.status === "eligibility_failed" ? (
          <>
            <span className="tag w">Not eligible</span> {app.eligibility_result}
          </>
        ) : (
          <>
            <span className="tag">Submitted</span> We are checking your application.
          </>
        )}
      </p>
    ) : (
      <p>When you submit, we check your details and documents against the {cat?.name || "category"} criteria.</p>
    ),
    <>
      <p className="mute">Amount due</p>
      <div className="num">{app?.fee_display || cat?.fee_display}</div>
      {invoiceId ? (
        <>
          <p className="mute">Pay securely with bKash, Nagad, Rocket or card (SSLCommerz).</p>
          <PayButton invoiceId={invoiceId} label="Pay now" className="btn g" />
        </>
      ) : (
        <p className="mute">The invoice appears here after your application passes the eligibility check.</p>
      )}
    </>,
    app ? (
      <p>
        Application <b>{app.application_no}</b>: <span className="tag w">{app.status.replace(/_/g, " ")}</span>
        <br />
        {app.status === "approved"
          ? "Approved. Your member portal and QR digital ID are ready."
          : app.status === "rejected"
            ? app.decision_note || "Your application was not approved."
            : "An admin reviews your application, usually within 2 working days. You will get an email."}
      </p>
    ) : (
      <p className="mute">Confirm your details. After admin approval we generate your member ID and QR digital ID.</p>
    ),
  ];

  const next = () => {
    if (st === 0) return me ? setSt(1) : undefined;
    if (st === 1) return editable ? saveForm() : setSt(2);
    if (st === 2) return setSt(3);
    if (st === 3) return editable ? submit() : setSt(stepFor(app));
    if (st === 4) return setSt(5);
    if (st === 5 && app?.status === "approved") window.location.href = "/member";
  };
  const label =
    busy ? "Please wait…" : st === 0 ? (me ? "Continue" : "") : st === 1 ? (editable ? "Save and continue" : "Continue") : st === 3 ? (editable ? "Submit application" : "Continue") : st === 5 ? (app?.status === "approved" ? "Open member portal" : "") : "Continue";

  if (me === undefined) return <div className="card">Loading…</div>;
  return (
    <div className="card">
      <div className="steps">
        {STEPS.map((s, i) => (
          <span key={s} className={i === st ? "on" : i < st ? "done" : ""}>
            {i < st ? "✓ " : ""}
            {s}
          </span>
        ))}
      </div>
      <div style={{ minHeight: 140 }}>{body[st]}</div>
      <div style={{ marginTop: 18, display: "flex", gap: 8 }}>
        <button type="button" className="btn ghost" style={{ visibility: st > (me ? 1 : 0) ? "visible" : "hidden" }} onClick={() => setSt(st - 1)}>
          Back
        </button>
        {label && (
          <button type="button" className="btn g" onClick={next} disabled={busy}>
            {label}
          </button>
        )}
      </div>
    </div>
  );
}
