"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { PayButton } from "@/components/actions";
import { toast } from "@/components/toast";
import { ApiError, api, getMe, queryParam, type Me } from "@/lib/api";

const STEPS = ["Create account", "Application form", "Upload documents", "Eligibility check", "Payment", "Review"];
export const DIVISIONS = ["dhaka", "chattogram", "rajshahi", "khulna", "barishal", "sylhet", "rangpur", "mymensingh"];
export const DOC_KINDS: [string, string][] = [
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
const docLabel = (k: string) => DOC_KINDS.find((d) => d[0] === k)?.[1] || k.replace(/_/g, " ");
const FIELD_LABELS: Record<string, string> = {
  category_code: "Membership category", full_name: "Full name", profession: "Profession", organization: "Organization",
  designation: "Designation", city: "City", division: "Division", experience_years: "Years of experience", education: "Education",
};
/** Types whose profession and organization are checked on submit (api/app/services/eligibility.py). */
const NEEDS_WORK = ["professional", "life"];

type Category = { code: string; name: string; fee_display: string; eligibility_note: string | null; required_document_kinds?: string[] };
type Doc = { id: string; kind: string; original_filename: string; status: string; review_note: string | null };
type App = {
  id: string; application_no: string; status: string; category_code: string; category_name: string; full_name: string;
  profession: string | null; organization: string | null; designation: string | null; city: string | null; division: string | null;
  experience_years: number | null; education: string | null; fee_poisha: number; fee_display: string; eligibility_result: string | null;
  correction_note: string | null; decision_note: string | null; documents: Doc[];
  invoice: { invoice_no: string; total_poisha: number; status: string } | null;
};
type Check = { missing: string[]; required_documents: string[] };

const EDITABLE = ["draft", "correction_requested", "eligibility_failed"];
const CLOSED = ["rejected", "withdrawn"];

function stepFor(a: App | null): number {
  if (!a || CLOSED.includes(a.status)) return a ? 5 : 1;
  if (a.status === "eligibility_failed") return 3;
  if (EDITABLE.includes(a.status)) return 1;
  if (a.status === "submitted") return 3;
  if (a.status === "payment_pending") return 4;
  return 5;
}

/** A plain sentence for an API error: validation errors name the form field, not-eligible lists what is missing. */
function explain(e: unknown): string {
  if (e instanceof ApiError) {
    const d = e.details as { fields?: { field: string | null; message: string }[]; missing?: string[] } | null;
    const f = d?.fields?.[0];
    if (f?.field) return `${FIELD_LABELS[f.field] || f.field}: ${f.message}`;
    if (d?.missing?.length) return `${e.message} ${d.missing.join(" ")}`;
    return e.message;
  }
  return e instanceof Error ? e.message : "Something went wrong";
}

const EMPTY_FORM = {
  category_code: "", full_name: "", profession: "", organization: "", designation: "", city: "", division: "", experience_years: "", education: "",
};

/** The apply flow. `category` preselects a membership type (the chat assistant passes it, BE-16). */
export function ApplyWizard({ category = "" }: { category?: string } = {}) {
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const [cats, setCats] = useState<Category[]>([]);
  const [app, setApp] = useState<App | null>(null);
  const [st, setSt] = useState(0);
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState(EMPTY_FORM);
  const [docKind, setDocKind] = useState("photo");
  const [invoiceId, setInvoiceId] = useState<string | null>(null);
  const [check, setCheck] = useState<Check | null>(null);
  const [uploadError, setUploadError] = useState("");

  const refreshCheck = useCallback(async (id: string | undefined) => {
    if (!id) return setCheck(null);
    setCheck(await api<Check>(`/v1/applications/${id}/eligibility`).catch(() => null));
  }, []);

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
      if (!(e instanceof ApiError && e.status === 404)) toast(explain(e));
    }
    setApp(a);
    const wanted = category || queryParam("category");
    setForm({
      category_code: a?.category_code || (wanted && c.some((x) => x.code === wanted) ? wanted : ""),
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
    if (a && !CLOSED.includes(a.status)) await refreshCheck(a.id);
    if (a?.invoice?.status === "open") {
      const inv = await api<{ id: string; invoice_no: string }[]>("/v1/me/invoices").catch(() => []);
      setInvoiceId(inv.find((i) => i.invoice_no === a!.invoice!.invoice_no)?.id || null);
    }
  }, [refreshCheck, category]);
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
      toast(explain(e));
    } finally {
      setBusy(false);
    }
  };
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setForm({ ...form, [k]: e.target.value });

  const cat = cats.find((c) => c.code === form.category_code);
  const closed = !!app && CLOSED.includes(app.status);
  const editable = !app || EDITABLE.includes(app.status);
  const required = check?.required_documents || cat?.required_document_kinds || [];
  const have = new Set((app?.documents || []).filter((d) => d.status === "uploaded" || d.status === "accepted").map((d) => d.kind));
  const needsWork = NEEDS_WORK.includes(form.category_code);
  const free = app ? app.fee_poisha === 0 : !!cat && /free|no payment/i.test(cat.fee_display);

  const saveForm = () =>
    run(async () => {
      const problems: string[] = [];
      if (!form.category_code) problems.push("membership type");
      if (form.full_name.trim().length < 2) problems.push("full name");
      if (!form.city.trim()) problems.push("city");
      if (!form.division) problems.push("division");
      if (needsWork && !form.profession.trim()) problems.push("profession");
      if (needsWork && form.organization.trim().length < 2) problems.push("organization");
      if (form.organization.trim() && form.organization.trim().length < 2) problems.push("organization (at least 2 letters)");
      if (problems.length) throw new Error(`Please fill in: ${[...new Set(problems)].join(", ")}`);
      const body = {
        ...Object.fromEntries(Object.entries(form).map(([k, v]) => [k, v.trim() || null])),
        experience_years: form.experience_years ? Number(form.experience_years) : null,
      };
      const a = app && !closed
        ? await api<App>(`/v1/applications/${app.id}`, { method: "PATCH", json: body })
        : await api<App>("/v1/applications", { method: "POST", json: body });
      setApp(a);
      await refreshCheck(a.id);
      toast("Application saved");
      setSt(2);
    });

  const upload = (file: File) =>
    run(async () => {
      setUploadError("");
      if (!app) throw new Error("Save the application form first");
      const fail = (msg: string) => {
        setUploadError(`${file.name} was not uploaded: ${msg}`);
        return new Error(msg);
      };
      if (file.size > 5 * 1024 * 1024) throw fail("This file is larger than 5 MB. Please choose a smaller file.");
      const fd = new FormData();
      fd.append("doc_type", docKind);
      fd.append("file", file);
      let doc: Doc;
      try {
        doc = await api<Doc>(`/v1/applications/${app.id}/documents`, { method: "POST", body: fd });
      } catch (e) {
        throw fail(explain(e));
      }
      const docs = [...app.documents, doc];
      setApp({ ...app, documents: docs });
      await refreshCheck(app.id);
      toast(`${docLabel(docKind)} uploaded`);
      const nextNeeded = required.find((k) => k !== docKind && !docs.some((d) => d.kind === k && d.status !== "rejected"));
      if (nextNeeded) setDocKind(nextNeeded);
    });

  const removeDoc = (d: Doc) =>
    run(async () => {
      if (!app) return;
      await api(`/v1/applications/${app.id}/documents/${d.id}/remove`, { method: "POST" });
      setApp({ ...app, documents: app.documents.filter((x) => x.id !== d.id) });
      await refreshCheck(app.id);
      toast(`${d.original_filename} removed`);
    });

  const submit = () =>
    run(async () => {
      if (!app) return;
      try {
        await api<App>(`/v1/applications/${app.id}/submit`, { method: "POST" });
        toast("Application submitted");
        await load();
      } catch (e) {
        if (e instanceof ApiError && e.status === 422) {
          const missing = (e.details as { missing?: string[] } | null)?.missing;
          if (missing) {
            setCheck({ missing, required_documents: required });
            setApp({ ...app, status: "eligibility_failed" });
            setSt(3);
            return toast("A few items are still missing. See the list below.");
          }
        }
        throw e;
      }
    });

  const startAgain = () => {
    setApp(null);
    setCheck(null);
    setInvoiceId(null);
    setForm({ ...EMPTY_FORM, full_name: me?.full_name || "" });
    setSt(1);
  };

  const goTo = (n: number) => {
    setSt(n);
    if (n === 2 && required.length) setDocKind(required.find((k) => !have.has(k)) || docKind);
    if (n === 3 && app) refreshCheck(app.id);
  };

  const req = (label: string) => `${label} (required)`;
  const body = [
    me ? (
      <p>
        Signed in as <b>{me.full_name}</b> ({me.email}). Continue to the application form.
      </p>
    ) : (
      <>
        <p>Create an account (or sign in) first. We email you a link to confirm your address.</p>
        <p style={{ marginTop: 12 }}>
          <Link className="btn g" href={`/register?next=${encodeURIComponent(`/apply${category ? `?category=${category}` : ""}`)}`}>
            Create an account
          </Link>{" "}
          <Link className="btn ghost" href={`/login?next=${encodeURIComponent(`/apply${category ? `?category=${category}` : ""}`)}`}>
            Sign in
          </Link>
        </p>
      </>
    ),
    <>
      {app?.correction_note && app.status === "correction_requested" && <p className="tag w">Correction requested: {app.correction_note}</p>}
      <label className="mute" htmlFor="apc">
        Membership type (required)
      </label>
      <select className="field" id="apc" value={form.category_code} onChange={set("category_code")} disabled={!editable && !closed} required>
        <option value="" disabled>
          Choose a membership type
        </option>
        {cats.map((x) => (
          <option key={x.code} value={x.code}>
            {x.name} · {x.fee_display}
          </option>
        ))}
      </select>
      {cat?.eligibility_note && <p className="mute" style={{ fontSize: 14 }}>Who can apply: {cat.eligibility_note}</p>}
      <input className="field" placeholder={req("Full name")} aria-label="Full name" value={form.full_name} onChange={set("full_name")} disabled={!editable && !closed} />
      <input className="field" placeholder={needsWork ? req("Profession") : "Profession"} aria-label="Profession" value={form.profession} onChange={set("profession")} disabled={!editable && !closed} />
      <input className="field" placeholder={needsWork ? req("Organization or institution") : "Organization or institution"} aria-label="Organization" value={form.organization} onChange={set("organization")} disabled={!editable && !closed} />
      <input className="field" placeholder="Designation" aria-label="Designation" value={form.designation} onChange={set("designation")} disabled={!editable && !closed} />
      <input className="field" placeholder={req("City")} aria-label="City" value={form.city} onChange={set("city")} disabled={!editable && !closed} />
      <select className="field" aria-label="Division" value={form.division} onChange={set("division")} disabled={!editable && !closed}>
        <option value="">{req("Division")}</option>
        {DIVISIONS.map((x) => (
          <option key={x} value={x}>
            {x[0].toUpperCase() + x.slice(1)}
          </option>
        ))}
      </select>
      <input className="field" type="number" min={0} max={70} placeholder={form.category_code === "life" ? req("Years of experience (10 or more)") : "Years of experience"} aria-label="Years of experience" value={form.experience_years} onChange={set("experience_years")} disabled={!editable && !closed} />
      <input className="field" placeholder="Highest education" aria-label="Education" value={form.education} onChange={set("education")} disabled={!editable && !closed} />
      <p className="mute" style={{ fontSize: 14 }}>Your profile is shown on the website only after admin approval.</p>
    </>,
    <>
      {required.length > 0 && (
        <div className="card sm" style={{ marginBottom: 12 }}>
          <b>Documents needed for {app?.category_name || cat?.name || "this membership"}</b>
          {required.map((k) => (
            <div key={k} className="row" style={{ padding: "4px 0" }}>
              <span>{docLabel(k)}</span>
              {have.has(k) ? <span className="tag">✓ Uploaded</span> : <span className="tag w">Needed</span>}
            </div>
          ))}
        </div>
      )}
      {editable ? (
        <>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
            <select className="field" style={{ maxWidth: 260, margin: 0 }} value={docKind} onChange={(e) => setDocKind(e.target.value)} aria-label="Document type">
              {DOC_KINDS.map(([k, l]) => (
                <option key={k} value={k}>
                  {l}
                  {required.includes(k) ? " (needed)" : ""}
                </option>
              ))}
            </select>
            <label className="btn ghost" style={{ margin: 0, opacity: busy ? 0.6 : 1 }}>
              {busy ? "Uploading…" : `Choose ${docLabel(docKind).toLowerCase()} file`}
              <input
                type="file"
                accept="application/pdf,image/*"
                hidden
                disabled={busy}
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) upload(f);
                  e.target.value = "";
                }}
              />
            </label>
          </div>
          <p className="mute" style={{ fontSize: 13 }}>First pick the document type, then choose the file. A PDF or a picture (JPG, PNG, WebP, GIF, BMP or TIFF), up to 5 MB each.</p>
          {uploadError && <p className="err" style={{ fontSize: 14 }}>{uploadError}</p>}
        </>
      ) : (
        <p className="mute" style={{ fontSize: 14 }}>Your documents were sent with the application.</p>
      )}
      <div className="card sm" style={{ marginTop: 10 }}>
        {app?.documents.length ? (
          app.documents.map((x) => (
            <div key={x.id} className="row" style={{ padding: "6px 0", gap: 8 }}>
              <span>
                {docLabel(x.kind)}: {x.original_filename}
                {x.status === "rejected" && x.review_note ? <span className="err"> · Not accepted: {x.review_note}</span> : null}
              </span>
              <span style={{ display: "flex", gap: 6, alignItems: "center" }}>
                <span className={x.status === "rejected" ? "tag w" : "mute"}>{x.status === "rejected" ? "not accepted" : x.status}</span>
                {editable && x.status !== "accepted" && (
                  <button type="button" className="mini no" disabled={busy} onClick={() => removeDoc(x)}>
                    Remove
                  </button>
                )}
              </span>
            </div>
          ))
        ) : (
          <span className="mute">No documents yet.</span>
        )}
      </div>
    </>,
    editable ? (
      <>
        {app?.status === "eligibility_failed" && <p className="tag w">Your last submission was missing some items. Fix them and submit again.</p>}
        {check === null ? (
          <p className="mute">Checking your application…</p>
        ) : check.missing.length ? (
          <>
            <p>Before you can submit, please complete:</p>
            <ul style={{ margin: "8px 0 8px 20px" }}>
              {check.missing.map((m) => (
                <li key={m}>{m}</li>
              ))}
            </ul>
            <p style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button type="button" className="btn ghost" onClick={() => goTo(1)}>
                Edit application form
              </button>
              <button type="button" className="btn ghost" onClick={() => goTo(2)}>
                Upload documents
              </button>
            </p>
          </>
        ) : (
          <p>
            <span className="tag">✓ Ready</span> Everything the {cat?.name || app?.category_name || "membership"} type asks for is here. Submit your application.
          </p>
        )}
      </>
    ) : (
      <p>
        <span className="tag">Submitted</span> We have your application and are checking it.
      </p>
    ),
    <>
      {free ? (
        <p>
          <span className="tag">No payment needed</span> This membership type is free to register. An admin reviews your application next.
        </p>
      ) : (
        <>
          <p className="mute">Amount due</p>
          <div className="num">{app?.fee_display || cat?.fee_display}</div>
          {app?.invoice?.status === "paid" ? (
            <p><span className="tag">✓ Paid</span> Thank you, your payment is received.</p>
          ) : invoiceId ? (
            <>
              <p className="mute">Pay securely with bKash, Nagad, Rocket or card (SSLCommerz).</p>
              <PayButton invoiceId={invoiceId} label="Pay now" className="btn g" />
            </>
          ) : (
            <p className="mute">The invoice appears here after you submit your application.</p>
          )}
        </>
      )}
    </>,
    app ? (
      <>
        <p>
          Application <b>{app.application_no}</b>: <span className="tag w">{app.status.replace(/_/g, " ")}</span>
          <br />
          {app.status === "approved"
            ? "Approved. Your member portal and QR digital ID are ready."
            : app.status === "rejected"
              ? app.decision_note || "Your application was not approved."
              : app.status === "withdrawn"
                ? "You withdrew this application."
                : app.status === "payment_pending"
                  ? "Please pay the membership fee (Payment step) so we can review your application."
                  : "An admin reviews your application, usually within 2 working days. You will get an email."}
        </p>
        {closed && (
          <p style={{ marginTop: 12 }}>
            <button type="button" className="btn g" onClick={startAgain}>
              Start a new application
            </button>
          </p>
        )}
      </>
    ) : (
      <p className="mute">Confirm your details. After admin approval we generate your member ID and QR digital ID.</p>
    ),
  ];

  const next = () => {
    if (st === 0) return me ? setSt(1) : undefined;
    if (st === 1) return editable || closed ? saveForm() : goTo(2);
    if (st === 2) return goTo(3);
    if (st === 3) return editable ? submit() : setSt(stepFor(app));
    if (st === 4) return setSt(5);
    if (st === 5 && app?.status === "approved") window.location.href = "/member";
  };
  const label = busy
    ? "Please wait…"
    : st === 0
      ? me ? "Continue" : ""
      : st === 1
        ? editable || closed ? "Save and continue" : "Continue"
        : st === 3
          ? editable ? (check && check.missing.length ? "" : "Submit application") : "Continue"
          : st === 5
            ? app?.status === "approved" ? "Open member portal" : ""
            : "Continue";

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
        <button type="button" className="btn ghost" style={{ visibility: st > (me ? 1 : 0) ? "visible" : "hidden" }} onClick={() => goTo(st - 1)}>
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
