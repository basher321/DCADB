// Membership application by conversation in the AI assistant chat (specs/web/02_chat_apply.md).
// The assistant asks one question at a time, takes text answers and files, checks each answer for mismatches
// (name against the account, city against division, experience against the type, file type, size, duplicates)
// and tells the applicant at once. It saves through the same applicant API as the /apply form
// (/v1/applications...), runs the server's eligibility check, submits, and then tells the applicant the
// current status of the application. No document is sent to any AI provider.
import { ApiError, api, getMe, type Me } from "@/lib/api";
import { DIVISIONS, DOC_KINDS } from "@/app/apply/wizard";
import type { Block } from "./chat";

export type Reply = { text: string; file?: File };
export type Mode = "text" | "password" | "file";
export type Io = {
  say: (b: string | Block[]) => void;
  ask: (b: string | Block[], o?: { mode?: Mode; choices?: string[] }) => Promise<Reply>;
};

/** Thrown when the applicant types "stop" or "cancel"; the chat ends the conversation politely. */
export class Stop extends Error {}
export const STOP_WORDS = /^(stop|cancel|stop for now|quit|exit|বাতিল|থামো)$/i;

type Category = { code: string; name: string; fee_display: string; eligibility_note: string | null; required_document_kinds?: string[] };
type Doc = { id: string; kind: string; original_filename: string; status: string; review_note: string | null };
type App = {
  id: string; application_no: string; status: string; category_code: string; category_name: string; full_name: string;
  profession: string | null; organization: string | null; designation: string | null; city: string | null; division: string | null;
  experience_years: number | null; education: string | null; fee_poisha: number; fee_display: string;
  correction_note: string | null; decision_note: string | null; documents: Doc[];
  invoice: { invoice_no: string; total_poisha: number; status: string } | null;
};
type Key = "full_name" | "profession" | "organization" | "designation" | "city" | "division" | "experience_years" | "education";
type Fields = Record<Key, string>;

const ORDER: Key[] = ["full_name", "profession", "organization", "designation", "city", "division", "experience_years", "education"];
const LABEL: Record<Key, string> = {
  full_name: "Full name", profession: "Profession", organization: "Organization", designation: "Designation", city: "City",
  division: "Division", experience_years: "Years of experience", education: "Highest education",
};
const QUESTION: Record<Key, string> = {
  full_name: "What is your full name, exactly as it is written on your national ID?",
  profession: "What is your profession? (for example: Network engineer, Data center manager)",
  organization: "Which organization or institution do you work or study at?",
  designation: "What is your designation (job title)?",
  city: "Which city or district do you live in?",
  division: "Which division is that in?",
  experience_years: "How many years of work experience do you have? Type a number.",
  education: "What is your highest education? (for example: BSc in CSE)",
};
const MAX_LEN: Record<Key, number> = {
  full_name: 120, profession: 120, organization: 200, designation: 120, city: 80, division: 20, experience_years: 2, education: 300,
};
/** Types whose profession and organization the server checks on submit (api/app/services/eligibility.py). */
const NEEDS_WORK = ["professional", "life"];
const EDITABLE = ["draft", "correction_requested", "eligibility_failed"];
const CLOSED = ["rejected", "withdrawn"];
const MAX_FILE = 5 * 1024 * 1024;
const SKIP = "Skip";

const STATUS: Record<string, [string, string]> = {
  draft: ["Draft", "It is saved but not sent yet."],
  submitted: ["Submitted", "We have your application and are checking it."],
  eligibility_failed: ["Some items are missing", "Please add the missing items and submit again."],
  correction_requested: ["Correction requested", "An admin asked you to correct something. Tap Apply to fix it here."],
  payment_pending: ["Waiting for your payment", "Please pay the membership fee. We review your application after the payment."],
  under_review: ["Under review", "An admin is reviewing your application, usually within 2 working days. Ask me \"my application status\" any time."],
  approved: ["Approved", "Welcome to DCAB! Your member portal and QR digital ID are ready."],
  rejected: ["Not approved", "Your application was not approved."],
  withdrawn: ["Withdrawn", "You withdrew this application."],
};

// The 64 districts of Bangladesh and their divisions, with common spellings, for the city/division check.
const DISTRICTS: Record<string, string[]> = {
  dhaka: ["dhaka", "faridpur", "gazipur", "gopalganj", "kishoreganj", "kishorganj", "madaripur", "manikganj", "munshiganj", "narayanganj", "narsingdi", "rajbari", "shariatpur", "tangail", "savar", "tongi"],
  chattogram: ["chattogram", "chittagong", "bandarban", "brahmanbaria", "chandpur", "cumilla", "comilla", "cox's bazar", "coxs bazar", "cox bazar", "coxsbazar", "feni", "khagrachhari", "khagrachari", "lakshmipur", "laxmipur", "noakhali", "rangamati"],
  rajshahi: ["rajshahi", "bogura", "bogra", "joypurhat", "naogaon", "natore", "chapainawabganj", "chapai nawabganj", "nawabganj", "pabna", "sirajganj"],
  khulna: ["khulna", "bagerhat", "chuadanga", "jashore", "jessore", "jhenaidah", "jhenaidaha", "kushtia", "magura", "meherpur", "narail", "satkhira"],
  barishal: ["barishal", "barisal", "barguna", "bhola", "jhalokathi", "jhalokati", "patuakhali", "pirojpur"],
  sylhet: ["sylhet", "habiganj", "moulvibazar", "maulvibazar", "sunamganj"],
  rangpur: ["rangpur", "dinajpur", "gaibandha", "kurigram", "lalmonirhat", "nilphamari", "panchagarh", "thakurgaon"],
  mymensingh: ["mymensingh", "jamalpur", "netrokona", "netrakona", "sherpur"],
};
// Words in a file name that suggest a document kind, for the "is this the right file?" check.
const NAME_HINTS: Record<string, RegExp> = {
  photo: /\b(photo|picture|selfie|passport[\s_-]*size)\b/i,
  national_id: /\b(nid|national[\s_-]*id|smart[\s_-]*card|voter)\b/i,
  passport: /\bpassport\b(?![\s_-]*size)/i,
  student_id: /\bstudent[\s_-]*id\b/i,
  employment_proof: /\b(employment|appointment|offer[\s_-]*letter|experience[\s_-]*letter|salary|job[\s_-]*letter)\b/i,
  academic_certificate: /\b(certificate|transcript|marksheet|degree|ssc|hsc|bsc|msc)\b/i,
  trade_license: /\b(trade[\s_-]*licen[cs]e)\b/i,
  recommendation_letter: /\b(recommendation|reference[\s_-]*letter)\b/i,
};

const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
const docLabel = (k: string) => DOC_KINDS.find((d) => d[0] === k)?.[1] || k.replace(/_/g, " ");
/** "Photo" -> "photo", "National ID" -> "national ID": for the middle of a sentence. */
const lc = (s: string) => (s.length > 1 && s[1] === s[1].toUpperCase() && /[A-Z]/.test(s[1]) ? s : s.charAt(0).toLowerCase() + s.slice(1));
const sentence = (s: string) => (/[.!?।]$/.test(s.trim()) ? s.trim() : `${s.trim()}.`);
const norm = (s: string) => s.normalize("NFC").toLowerCase().replace(/[^\p{L}\p{N}\s]/gu, " ").split(/\s+/).filter(Boolean).join(" ");
const bnDigits = (s: string) => s.replace(/[০-৯]/g, (d) => String("০১২৩৪৫৬৭৮৯".indexOf(d)));
const isSkip = (t: string) => /^(skip|no|none|n\/a|na|-)$/i.test(t.trim());

function districtDivision(city: string): string | null {
  const c = norm(city).replace(/\b(city|district|zila|sadar)\b/g, "").trim();
  if (!c) return null;
  for (const [div, names] of Object.entries(DISTRICTS)) if (names.some((n) => c === norm(n) || c.split(" ").includes(norm(n)))) return div;
  return null;
}

function divisionOf(answer: string): string | null {
  const a = norm(answer).replace(/\bdivision\b/g, "").trim();
  return DIVISIONS.find((d) => a === d || a.startsWith(d)) || districtDivision(a);
}

function explain(e: unknown): string {
  if (e instanceof ApiError) {
    const d = e.details as { fields?: { field: string | null; message: string }[]; missing?: string[] } | null;
    const f = d?.fields?.[0];
    if (f?.field) return `${LABEL[f.field as Key] || f.field}: ${f.message}`;
    if (d?.missing?.length) return `${e.message} ${d.missing.join(" ")}`;
    return e.message;
  }
  return e instanceof Error ? e.message : "Something went wrong.";
}

async function sha256(file: File): Promise<string> {
  try {
    const buf = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
    return Array.from(new Uint8Array(buf), (b) => b.toString(16).padStart(2, "0")).join("");
  } catch {
    return `${file.name}:${file.size}`;
  }
}

async function mine(): Promise<App | null> {
  try {
    return await api<App>("/v1/applications/mine");
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return null;
    throw e;
  }
}

// --- status -------------------------------------------------------------------------------------------------------

/** The current status of the applicant's application, with the next step (and Pay now when a fee is due). */
async function statusBlocks(app: App): Promise<Block[]> {
  const [label, next] = STATUS[app.status] || [cap(app.status.replace(/_/g, " ")), ""];
  const blocks: Block[] = [
    { type: "text", title: `Application ${app.application_no}`, text: `${app.category_name} membership. Status: ${label}.` },
  ];
  if (app.status === "rejected" && app.decision_note) blocks.push({ type: "text", title: "Reason", text: app.decision_note });
  else if (app.status === "correction_requested" && app.correction_note) blocks.push({ type: "text", title: "Admin's note", text: app.correction_note });
  if (next) blocks.push({ type: "text", text: next });
  if (app.status === "payment_pending" && app.invoice?.status === "open") {
    const inv = await api<{ id: string; invoice_no: string }[]>("/v1/me/invoices").catch(() => []);
    const id = inv.find((i) => i.invoice_no === app.invoice!.invoice_no)?.id;
    blocks.push({ type: "text", title: "Amount due", text: app.fee_display });
    if (id) blocks.push({ type: "pay", token: id, text: "Pay with bKash, Nagad, Rocket or card (SSLCommerz)." });
    else blocks.push({ type: "actions", actions: [{ label: "Open my invoices", kind: "link", value: "/member" }] });
  }
  if (app.status === "approved") blocks.push({ type: "actions", actions: [{ label: "Open member portal", kind: "link", value: "/member" }] });
  return blocks;
}

/** "What is my application status?" in the chat. */
export async function runStatus(io: Io): Promise<void> {
  const me = await getMe().catch(() => null);
  if (!me) {
    return io.say([
      { type: "text", text: "Please sign in first, then I can tell you the status of your application." },
      { type: "actions", actions: [{ label: "Apply or sign in here", kind: "apply", value: "" }] },
    ]);
  }
  const app = await mine();
  if (!app) {
    return io.say([
      { type: "text", text: "You have no membership application yet. I can help you apply right here." },
      { type: "actions", actions: [{ label: "Start my application", kind: "apply", value: "" }] },
    ]);
  }
  io.say(await statusBlocks(app));
}

// --- account --------------------------------------------------------------------------------------------------------

async function askEmail(io: Io, q: string): Promise<string> {
  for (;;) {
    const e = (await io.ask(q)).text.trim();
    if (/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(e)) return e;
    q = "That does not look like an email address. Please type it again (for example: name@example.com).";
  }
}

async function signIn(io: Io): Promise<Me | null> {
  const r = await io.ask("First I need your DCAB account. Do you already have one?", { choices: ["Yes, sign me in", "No, create an account"] });
  if (/^no|create/i.test(r.text)) return register(io);
  let email = await askEmail(io, "What is your account email address?");
  for (;;) {
    const pw = (await io.ask("And your password? (It is hidden and never shown in the chat.)", { mode: "password" })).text;
    try {
      const { user } = await api<{ user: Me }>("/v1/auth/login", { method: "POST", json: { email, password: pw } });
      io.say(`Thank you, ${user.full_name.split(" ")[0]}. You are signed in.`);
      return user;
    } catch (e) {
      const again = await io.ask(`I could not sign you in: ${explain(e)}`, {
        choices: ["Try the password again", "Use another email", "Create an account", "Stop for now"],
      });
      if (/create/i.test(again.text)) return register(io);
      if (/another email/i.test(again.text)) email = await askEmail(io, "What is your account email address?");
    }
  }
}

async function register(io: Io): Promise<null> {
  let name = "";
  while (name.length < 2 || name.length > 120) {
    name = (await io.ask("Let's create your account. What is your full name, exactly as on your national ID?")).text.trim().replace(/\s+/g, " ");
    if (name.length < 2 || name.length > 120) io.say("Please type your full name (2 to 120 letters).");
  }
  let email = await askEmail(io, "What email address should we use? We send a confirmation link there.");
  const ph = (await io.ask("Your mobile number? (optional)", { choices: [SKIP] })).text.trim();
  const phone = isSkip(ph) ? null : bnDigits(ph);
  for (;;) {
    const pw = (await io.ask("Choose a password of at least 10 characters. (It is hidden.)", { mode: "password" })).text;
    if (pw.length < 10) {
      io.say("That password is too short. Please use at least 10 characters.");
      continue;
    }
    const pw2 = (await io.ask("Please type the same password again.", { mode: "password" })).text;
    if (pw2 !== pw) {
      io.say("The two passwords do not match. Let's try again.");
      continue;
    }
    try {
      await api("/v1/auth/register", { method: "POST", json: { email, full_name: name, password: pw, phone } });
      io.say([
        { type: "text", text: `Your account is created. We sent a confirmation link to ${email}. Open the link in that email, then come back here and tap Apply. I will continue your application from there.` },
        { type: "actions", actions: [{ label: "I have confirmed, continue", kind: "apply", value: "" }] },
      ]);
      return null;
    } catch (e) {
      const msg = explain(e);
      io.say(`I could not create the account: ${msg}`);
      if (/email/i.test(msg)) email = await askEmail(io, "Please type another email address.");
    }
  }
}

// --- the application conversation ---------------------------------------------------------------------------------

async function chooseCategory(io: Io, cats: Category[], wanted: string, why = "Which membership type do you want to apply for?"): Promise<Category> {
  const pre = cats.find((c) => c.code === wanted);
  if (pre) {
    const docs = (pre.required_document_kinds || []).map(docLabel).join(", ");
    io.say(`You chose ${pre.name} (${pre.fee_display}).` + (pre.eligibility_note ? ` Who can apply: ${sentence(pre.eligibility_note)}` : "") + (docs ? ` You will need: ${docs}.` : ""));
    return pre;
  }
  const choices = cats.map((c) => `${c.name} · ${c.fee_display}`);
  for (;;) {
    const r = (await io.ask(why, { choices })).text;
    const t = norm(r);
    const c = cats.find((x, i) => r === choices[i] || t === norm(x.name) || t === x.code || t.startsWith(norm(x.name)));
    if (c) {
      if (c.eligibility_note) io.say(`${c.name}: ${c.eligibility_note}`);
      return c;
    }
    why = "Please choose one of these membership types.";
  }
}

function optional(k: Key, cat: Category): boolean {
  if (k === "full_name" || k === "city" || k === "division") return false;
  if (k === "profession" || k === "organization") return !NEEDS_WORK.includes(cat.code);
  if (k === "experience_years") return cat.code !== "life";
  return true;
}

/** Ask one field, check it, notify any mismatch and store the answer in f. Returns false to change the type. */
async function askField(io: Io, k: Key, f: Fields, cat: Category, me: Me, changing = false): Promise<boolean> {
  const opt = optional(k, cat);
  let q = QUESTION[k] + (changing && f[k] ? ` (now: ${k === "division" ? cap(f[k]) : f[k]})` : "");
  let guessed = false;
  for (;;) {
    const choices: string[] = [];
    if (k === "full_name" && me.full_name && !changing) choices.push(me.full_name);
    if (k === "division") {
      const guess = guessed ? null : districtDivision(f.city);
      guessed = true;
      if (guess) {
        const r = await io.ask(`${f.city} is in ${cap(guess)} division. Is that right?`, { choices: [`Yes, ${cap(guess)}`, "No, choose another"] });
        if (/^yes/i.test(r.text)) {
          f.division = guess;
          return true;
        }
      }
      DIVISIONS.forEach((d) => choices.push(cap(d)));
    }
    if (opt) choices.push(SKIP);
    const raw = (await io.ask(q, { choices })).text.trim().replace(/\s+/g, " ");

    if (opt && (raw === SKIP || isSkip(raw))) {
      f[k] = "";
      return true;
    }
    if (!raw) {
      q = `Please answer: ${QUESTION[k]}`;
      continue;
    }
    if (raw.length > MAX_LEN[k] && k !== "experience_years") {
      q = `That is too long (at most ${MAX_LEN[k]} characters). ${QUESTION[k]}`;
      continue;
    }

    if (k === "full_name") {
      if (raw.length < 2) {
        q = "Your name needs at least 2 letters. What is your full name?";
        continue;
      }
      if (me.full_name && norm(raw) !== norm(me.full_name)) {
        const r = await io.ask(
          `Mismatch: you typed "${raw}" but your account name is "${me.full_name}". The name must be the same as on your national ID. Which one is right?`,
          { choices: [raw, me.full_name, "Type it again"] },
        );
        if (/^type it again$/i.test(r.text)) continue;
        f.full_name = r.text.trim() === me.full_name ? me.full_name : raw;
        return true;
      }
      f.full_name = raw;
      return true;
    }
    if (k === "organization" && raw.length < 2) {
      q = "The organization name needs at least 2 letters. Which organization do you work or study at?";
      continue;
    }
    if (k === "division") {
      const d = divisionOf(raw);
      if (!d) {
        q = "Please choose one of the 8 divisions.";
        continue;
      }
      const fromCity = districtDivision(f.city);
      if (fromCity && fromCity !== d) {
        const r = await io.ask(`Mismatch: ${f.city} is in ${cap(fromCity)} division, but you chose ${cap(d)}. Which one is right?`, {
          choices: [cap(fromCity), cap(d), "Change my city"],
        });
        if (/change my city/i.test(r.text)) {
          await askField(io, "city", f, cat, me, true);
          continue;
        }
        f.division = divisionOf(r.text) || d;
        return true;
      }
      f.division = d;
      return true;
    }
    if (k === "experience_years") {
      const n = Number(bnDigits(raw).replace(/\s*(years?|yrs?|বছর)\s*$/i, ""));
      if (!Number.isInteger(n) || n < 0 || n > 70) {
        q = "Please type a whole number of years between 0 and 70.";
        continue;
      }
      if (cat.code === "life" && n < 10) {
        const r = await io.ask(`Mismatch: ${cat.name} membership needs at least 10 years of experience, but you have ${n}. What would you like to do?`, {
          choices: ["Type the number again", "Choose another membership type"],
        });
        if (/another/i.test(r.text)) return false;
        continue;
      }
      f.experience_years = String(n);
      return true;
    }
    f[k] = raw;
    return true;
  }
}

/** Ask every field of the form in order (a type change asks again for what the new type needs). */
async function askAll(io: Io, f: Fields, holder: { cat: Category }, cats: Category[], me: Me, from = 0): Promise<void> {
  for (let i = from; i < ORDER.length; i++) {
    if (!(await askField(io, ORDER[i], f, holder.cat, me))) {
      holder.cat = await otherType(io, cats);
      i--; // the same question again under the new type's rules
    }
  }
  await askChanged(io, f, holder, cats, me); // a type change may need a field that was skipped before
}

async function otherType(io: Io, cats: Category[]): Promise<Category> {
  const c = await chooseCategory(io, cats.filter((x) => x.code !== "life"), "", "Which membership type would you like instead?");
  io.say(`OK, ${c.name}.`);
  return c;
}

/** After a type change only the fields the new type needs and that are still empty are asked. */
async function askChanged(io: Io, f: Fields, holder: { cat: Category }, cats: Category[], me: Me): Promise<void> {
  for (const k of ORDER) {
    if (f[k] || optional(k, holder.cat)) continue;
    if (!(await askField(io, k, f, holder.cat, me))) holder.cat = await otherType(io, cats);
  }
}

function body(f: Fields, cat: Category) {
  const v = (k: Key) => f[k].trim() || null;
  return {
    category_code: cat.code, full_name: v("full_name"), profession: v("profession"), organization: v("organization"),
    designation: v("designation"), city: v("city"), division: v("division"),
    experience_years: f.experience_years ? Number(f.experience_years) : null, education: v("education"),
  };
}

/** Save the answers (create or update). A field the server refuses is asked again. */
async function save(io: Io, app: App | null, f: Fields, holder: { cat: Category }, cats: Category[], me: Me): Promise<App> {
  for (let tries = 0; ; tries++) {
    try {
      return app
        ? await api<App>(`/v1/applications/${app.id}`, { method: "PATCH", json: body(f, holder.cat) })
        : await api<App>("/v1/applications", { method: "POST", json: body(f, holder.cat) });
    } catch (e) {
      if (e instanceof ApiError && e.status === 409 && !app) {
        const existing = await mine();
        if (existing && EDITABLE.includes(existing.status)) {
          app = existing;
          continue;
        }
      }
      const field = (e instanceof ApiError && (e.details as { fields?: { field: string | null }[] } | null)?.fields?.[0]?.field) || null;
      io.say(`I could not save that: ${explain(e)}`);
      if (field && field in LABEL && tries < 5) {
        await askField(io, field as Key, f, holder.cat, me, true);
        continue;
      }
      if (field === "category_code" && tries < 5) {
        holder.cat = await chooseCategory(io, cats, "");
        continue;
      }
      throw e;
    }
  }
}

/** Ask for every required document still missing, checking each file before it is uploaded. */
async function documents(io: Io, app: App, required: string[], hashes: Map<string, string>, replace = false): Promise<App> {
  const have = new Set(app.documents.filter((d) => d.status === "uploaded" || d.status === "accepted").map((d) => d.kind));
  const todo = replace ? required : required.filter((k) => !have.has(k));
  if (todo.length && !replace) io.say(`Now your documents. I need ${todo.length === 1 ? "one file" : `${todo.length} files`}: ${todo.map(docLabel).join(", ")}. Each one a PDF or a picture, up to 5 MB.`);
  for (const kind of todo) {
    const label = docLabel(kind);
    if (replace && app.documents.some((d) => d.kind === kind && d.status === "accepted")) {
      io.say(`Your ${lc(label)} is already accepted by an admin, so it stays as it is.`);
      continue;
    }
    const rejected = app.documents.find((d) => d.kind === kind && d.status === "rejected");
    const old = rejected || (replace ? app.documents.find((d) => d.kind === kind && d.status === "uploaded") : undefined);
    let q = rejected
      ? `Your earlier ${lc(label)} was not accepted${rejected.review_note ? `: ${sentence(rejected.review_note)}` : "."} Please upload a new one with the 📎 button.`
      : `Please upload your ${lc(label)} with the 📎 button.`;
    for (;;) {
      const r = await io.ask(q, { mode: "file" });
      const file = r.file;
      if (!file) {
        q = `I need a file here. Tap 📎 to choose your ${lc(label)}.`;
        continue;
      }
      const isImage = file.type.startsWith("image/");
      if (!isImage && file.type !== "application/pdf") {
        q = `Mismatch: ${file.name} is not a PDF or a picture. Please choose a PDF, JPG or PNG of your ${lc(label)}.`;
        continue;
      }
      if (file.size > MAX_FILE) {
        q = `${file.name} is larger than 5 MB. Please choose a smaller file (a photo from your phone or a scanned PDF).`;
        continue;
      }
      if (kind === "photo" && !isImage) {
        q = "Mismatch: your photo must be a picture (JPG or PNG), not a PDF. Please choose a picture of yourself.";
        continue;
      }
      const hash = await sha256(file);
      const used = hashes.get(hash);
      if (used && used !== kind) {
        q = `Mismatch: this is the same file you uploaded as your ${lc(docLabel(used))}. Please choose your ${lc(label)}.`;
        continue;
      }
      const looksLike = Object.entries(NAME_HINTS).find(([k, re]) => k !== kind && re.test(file.name) && !(NAME_HINTS[kind]?.test(file.name)));
      if (looksLike) {
        const c = await io.ask(`The file name "${file.name}" looks like a ${lc(docLabel(looksLike[0]))}, but I asked for your ${lc(label)}. Is it the right file?`, {
          choices: ["Yes, it is the right file", "No, choose another file"],
        });
        if (!/^yes/i.test(c.text)) {
          q = `Please choose your ${lc(label)} with the 📎 button.`;
          continue;
        }
      }
      const fd = new FormData();
      fd.append("doc_type", kind);
      fd.append("file", file);
      try {
        const doc = await api<Doc>(`/v1/applications/${app.id}/documents`, { method: "POST", body: fd });
        hashes.set(hash, kind);
        app = { ...app, documents: [...app.documents, doc] };
        if (old) await api(`/v1/applications/${app.id}/documents/${old.id}/remove`, { method: "POST" }).catch(() => null);
        io.say(`✓ ${label} received (${file.name}).`);
        break;
      } catch (e) {
        q = `${file.name} was not uploaded: ${explain(e)} Please try another file.`;
      }
    }
  }
  return (await mine()) || app;
}

/** Every mismatch the chat can see before the server's check: returned as plain sentences with the field. */
function mismatches(f: Fields, cat: Category): { key: Key | null; text: string }[] {
  const out: { key: Key | null; text: string }[] = [];
  if (f.full_name.trim().length < 2) out.push({ key: "full_name", text: "Your full name is missing." });
  if (!f.city.trim()) out.push({ key: "city", text: "Your city is missing." });
  if (!f.division) out.push({ key: "division", text: "Your division is missing." });
  // city against division is checked when the division is answered; the applicant may confirm a difference there
  if (NEEDS_WORK.includes(cat.code) && !f.profession.trim()) out.push({ key: "profession", text: `${cat.name} membership needs your profession.` });
  if (NEEDS_WORK.includes(cat.code) && f.organization.trim().length < 2) out.push({ key: "organization", text: `${cat.name} membership needs your organization.` });
  if (cat.code === "life" && Number(f.experience_years || 0) < 10) out.push({ key: "experience_years", text: `${cat.name} membership needs at least 10 years of experience.` });
  return out;
}

const KEY_OF_MESSAGE: [RegExp, Key][] = [
  [/full name/i, "full_name"], [/city/i, "city"], [/division/i, "division"], [/profession/i, "profession"],
  [/organization/i, "organization"], [/experience/i, "experience_years"],
];

function summary(f: Fields, cat: Category, app: App): Block[] {
  const rows: Block[] = [{ type: "text", text: "Please check your application:" }, { type: "text", title: "Membership type", text: `${cat.name} (${app.fee_display})` }];
  for (const k of ORDER) if (f[k]) rows.push({ type: "text", title: LABEL[k], text: k === "division" ? cap(f[k]) : f[k] });
  const docs = app.documents.filter((d) => d.status !== "rejected").map((d) => `${docLabel(d.kind)} (${d.original_filename})`);
  rows.push({ type: "text", title: "Documents", text: docs.length ? docs.join(", ") : "none" });
  return rows;
}

function fieldsOf(app: App | null, me: Me): Fields {
  return {
    full_name: app?.full_name || me.full_name || "", profession: app?.profession || "", organization: app?.organization || "",
    designation: app?.designation || "", city: app?.city || "", division: app?.division || "",
    experience_years: app?.experience_years != null ? String(app.experience_years) : "", education: app?.education || "",
  };
}

/** The whole conversation: account, type, questions, documents, checks, summary, submit, status. */
export async function runApply(io: Io, wanted: string): Promise<void> {
  let me = await getMe().catch(() => null);
  if (!me) {
    me = await signIn(io);
    if (!me) return;
  }
  const cats = await api<Category[]>("/v1/membership/categories").catch(() => [] as Category[]);
  if (!cats.length) return io.say("Membership types are not available right now. Please try again later.");

  let app = await mine();
  if (app && !EDITABLE.includes(app.status) && !CLOSED.includes(app.status)) {
    io.say(`You already have an application, ${me.full_name.split(" ")[0]}. Here is its current status:`);
    return io.say(await statusBlocks(app));
  }
  if (app && CLOSED.includes(app.status)) {
    io.say(await statusBlocks(app));
    const r = await io.ask("Do you want to start a new application?", { choices: ["Yes, start a new one", "No"] });
    if (!/^yes/i.test(r.text)) return io.say("OK. Ask me anything else about DCAB.");
    app = null;
  }

  const holder = { cat: cats[0] };
  const f = fieldsOf(app, me);
  if (app) {
    holder.cat = cats.find((c) => c.code === app!.category_code) || (await chooseCategory(io, cats, ""));
    io.say(`Welcome back, ${me.full_name.split(" ")[0]}. Let's finish your ${holder.cat.name} application ${app.application_no}.`);
    if (app.status === "correction_requested" && app.correction_note) io.say([{ type: "text", title: "An admin asked for a correction", text: app.correction_note }]);
    if (app.status === "eligibility_failed") io.say("Your last submission was missing some items. I will help you add them.");
  } else {
    io.say("Great, I will help you apply for DCAB membership right here. I will ask a few questions, one at a time. Type stop at any time to pause; your answers are saved as a draft.");
    holder.cat = await chooseCategory(io, cats, wanted);
    await askAll(io, f, holder, cats, me);
    app = await save(io, null, f, holder, cats, me);
    io.say(`Saved as draft ${app.application_no}.`);
  }

  const hashes = new Map<string, string>();
  for (let round = 0; round < 20; round++) {
    // 1. the chat's own mismatch checks on the answers
    const found = mismatches(f, holder.cat);
    if (found.length) {
      io.say([{ type: "text", title: "Please fix", text: found.map((m) => m.text).join(" ") }]);
      for (const k of [...new Set(found.map((m) => m.key).filter(Boolean) as Key[])]) {
        if (!(await askField(io, k, f, holder.cat, me, true))) holder.cat = await otherType(io, cats);
      }
      app = await save(io, app, f, holder, cats, me);
      continue;
    }
    // 2. documents the type asks for
    const check = await api<{ missing: string[]; required_documents: string[] }>(`/v1/applications/${app.id}/eligibility`);
    app = await documents(io, app, check.required_documents, hashes);
    // 3. the server's eligibility check (the same one submit runs)
    const again = await api<{ missing: string[]; required_documents: string[] }>(`/v1/applications/${app.id}/eligibility`);
    if (again.missing.length) {
      io.say([{ type: "text", title: "Still missing", text: again.missing.join(" ") }]);
      const keys = [...new Set(again.missing.map((m) => KEY_OF_MESSAGE.find(([re]) => re.test(m))?.[1]).filter(Boolean) as Key[])];
      for (const k of keys) {
        if (!(await askField(io, k, f, holder.cat, me, true))) holder.cat = await otherType(io, cats);
      }
      if (keys.length) app = await save(io, app, f, holder, cats, me);
      continue;
    }
    // 4. everything is in order: the applicant checks and submits
    io.say("✓ Everything matches and nothing is missing.");
    const r = await io.ask(summary(f, holder.cat, app), { choices: ["Submit my application", "Change something", "Stop for now"] });
    if (/stop/i.test(r.text)) throw new Stop();
    if (!/change/i.test(r.text) && !/^(submit|send|yes)(\s|$)/i.test(r.text.trim())) {
      io.say("Please tap Submit my application, Change something or Stop for now.");
      continue;
    }
    if (/change/i.test(r.text)) {
      const picks = ["Membership type", ...ORDER.map((k) => LABEL[k]), "Add or replace a document"];
      const p = (await io.ask("What would you like to change?", { choices: picks })).text;
      if (p === "Membership type") holder.cat = await chooseCategory(io, cats, "");
      else if (/document/i.test(p)) {
        const kinds = DOC_KINDS.map(([, l]) => l);
        const k = (await io.ask("Which document?", { choices: kinds })).text;
        const kind = DOC_KINDS.find(([, l]) => l === k)?.[0];
        if (kind) app = await documents(io, app, [kind], hashes, true);
        continue;
      } else {
        const key = ORDER.find((k) => LABEL[k] === p);
        if (key && !(await askField(io, key, f, holder.cat, me, true))) holder.cat = await otherType(io, cats);
        const fromCity = key === "city" ? districtDivision(f.city) : null;
        if (fromCity && fromCity !== f.division) await askField(io, "division", f, holder.cat, me, true); // city and division must agree
      }
      app = await save(io, app, f, holder, cats, me);
      continue;
    }
    try {
      app = await api<App>(`/v1/applications/${app.id}/submit`, { method: "POST" });
    } catch (e) {
      if (e instanceof ApiError && e.status === 422) {
        io.say(`Not sent yet: ${explain(e)}`);
        app = (await mine()) || app;
        continue;
      }
      throw e;
    }
    io.say(`Thank you, ${me.full_name.split(" ")[0]}! Your application is sent. You will also find it in your notifications on the member portal.`);
    return io.say(await statusBlocks(app));
  }
  io.say("Let's stop here for now; your application is saved as a draft. Tap Apply to continue later.");
}
