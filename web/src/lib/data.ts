// Site content ported from the prototype (Data-Center-Association-Bangladesh.html).
// These are placeholders until each section is wired to the DCAB API (api.dcaban.org).

export type NavLink = { href: string; label: string };
export const NAV: { label: string; links: NavLink[] }[] = [
  {
    label: "Organization",
    links: [
      { href: "/about", label: "About" },
      { href: "/leadership", label: "Leadership" },
      { href: "/committees", label: "Committees" },
      { href: "/cab", label: "Cloud Association of Bangladesh" },
      { href: "/bitpfc", label: "Bangladesh ICT Professional Friends Club" },
    ],
  },
  {
    label: "Membership",
    links: [
      { href: "/membership", label: "Types and fees" },
      { href: "/directory", label: "Member directory" },
      { href: "/apply", label: "Apply online" },
    ],
  },
  {
    label: "Community",
    links: [
      { href: "/events", label: "Events" },
      { href: "/training", label: "Training" },
    ],
  },
  {
    label: "Resources",
    links: [
      { href: "/publications", label: "Publications" },
      { href: "/news", label: "News and notices" },
      { href: "/gallery", label: "Gallery" },
      { href: "/partners", label: "Partners" },
    ],
  },
  {
    label: "Portals",
    links: [
      { href: "/member", label: "Member portal" },
      { href: "/admin", label: "Admin portal" },
      { href: "/platform", label: "Online services" },
    ],
  },
];

export type Plan = { name: string; fee: string; perks: string[]; who: string };
export const PLANS: Plan[] = [
  { name: "Student", fee: "৳500", perks: ["Directory listing", "Digital ID", "Event discounts"], who: "Currently enrolled" },
  { name: "Professional", fee: "৳2,000", perks: ["Everything in Student", "Certificates", "Committee eligibility", "Career network"], who: "Practising or graduate" },
  { name: "Life member", fee: "৳25,000", perks: ["One-time payment", "Voting rights", "Priority support", "Lifetime ID"], who: "10+ years of service" },
  { name: "General / Associate", fee: "৳1,000", perks: ["Member portal access", "Digital ID after approval", "Event registration", "Listed in directory after admin approval"], who: "Open to all interested professionals" },
];

export type Ev = { day: string; mon: string; title: string; where: string };
export const EVENTS: Ev[] = [
  { day: "12", mon: "Dec", title: "Annual general meeting", where: "Dhaka · Members only" },
  { day: "20", mon: "Dec", title: "Continuing education workshop", where: "Online · Free" },
  { day: "09", mon: "Jan", title: "Regional networking evening", where: "Chattogram · ৳300" },
  { day: "24", mon: "Jan", title: "National conference 2027", where: "Dhaka · ৳1,500" },
];

export type Person = { name: string; profession: string; city: string };
export const PEOPLE: Person[] = [
  { name: "Tahmina Akter", profession: "Architect", city: "Dhaka" },
  { name: "Rahim Uddin", profession: "Civil engineer", city: "Chattogram" },
  { name: "Nusrat Jahan", profession: "Pharmacist", city: "Sylhet" },
  { name: "Imran Hossain", profession: "Data analyst", city: "Dhaka" },
  { name: "Farhana Islam", profession: "Lecturer", city: "Rajshahi" },
  { name: "Sabbir Ahmed", profession: "Accountant", city: "Khulna" },
  { name: "Mehnaz Rahman", profession: "Physician", city: "Dhaka" },
  { name: "Arif Chowdhury", profession: "Surveyor", city: "Gazipur" },
];

export const MEMBER_COUNTS = { life: 126, pro: 538, gen: 620 };
export const totalMembers = () => MEMBER_COUNTS.life + MEMBER_COUNTS.pro + MEMBER_COUNTS.gen;

export const NEWS = [
  { date: "18 Nov 2026", kind: "Notice", title: "Membership renewal opens for 2027" },
  { date: "10 Nov 2026", kind: "Announcement", title: "New divisional committee formed in Rangpur" },
  { date: "02 Nov 2026", kind: "Notice", title: "Updated code of conduct now available" },
];

// HERO SLIDER — images or videos, 1840×690 (8:3). Videos play muted and advance when finished.
const banner = (a: string, b: string, n: number) =>
  `data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 1840 690'><defs><linearGradient id='g' x1='0' y1='0' x2='1' y2='1'><stop offset='0' stop-color='%23${a}'/><stop offset='1' stop-color='%23${b}'/></linearGradient></defs><rect width='1840' height='690' fill='url(%23g)'/><text x='920' y='360' text-anchor='middle' font-family='sans-serif' font-size='54' fill='white' fill-opacity='.8'>Banner ${n} — 1840×690</text></svg>`;
export type Slide = { type: "image" | "video"; src: string; href?: string; poster?: string };
export const SLIDES: Slide[] = [
  { type: "image", src: banner("13294b", "1b6b5f", 1) },
  { type: "image", src: banner("8a4b12", "f0a73a", 2) },
  { type: "image", src: banner("1c2f66", "2d6ab0", 3) },
];

// LATEST UPDATES — poster 4:5 (800×1000). A Video with `video` set opens in a popup.
const poster = (a: string, b: string, label: string) =>
  `data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 800 1000'><defs><linearGradient id='g' x1='0' y1='0' x2='1' y2='1'><stop offset='0' stop-color='%23${a}'/><stop offset='1' stop-color='%23${b}'/></linearGradient></defs><rect width='800' height='1000' fill='url(%23g)'/><text x='400' y='510' text-anchor='middle' font-family='sans-serif' font-size='44' fill='white' fill-opacity='.85'>${label}</text></svg>`;
export type Update = { kind: "Blog" | "Video" | "Post"; img: string; title: string; date: string; href: string; video?: string };
export const UPDATES: Update[] = [
  { kind: "Blog", img: poster("13294b", "1b6b5f", "Blog poster 4:5"), title: "Why membership renewal matters for 2027", date: "18 Nov 2026", href: "/news" },
  { kind: "Video", img: poster("8a4b12", "f0a73a", "Video poster 4:5"), title: "Highlights from the Annual Conference", date: "12 Nov 2026", href: "/events", video: "" },
  { kind: "Post", img: poster("1c2f66", "2d6ab0", "Post poster 4:5"), title: "New divisional committee formed in Rangpur", date: "10 Nov 2026", href: "/committees" },
  { kind: "Blog", img: poster("0f4d44", "3aa38f", "Blog poster 4:5"), title: "Updated code of conduct: what changed", date: "02 Nov 2026", href: "/news" },
];

// LEADERSHIP — 10 people shown as a pyramid: 1 + 2 + 3 + 4.
export type Leader = { name: string; role: string; img?: string; tag?: string; bio?: string; email?: string; phone?: string };
const ec = "Executive Committee";
export const LEADERS: Leader[] = [
  { name: "Dr. Kamal Hasan", role: "President", tag: ec },
  { name: "Lutfa Begum", role: "Vice President", tag: ec },
  { name: "Shirin Sultana", role: "General Secretary", tag: ec },
  { name: "Habib Rahman", role: "Joint Secretary", tag: ec },
  { name: "Anwar Karim", role: "Treasurer", tag: ec },
  { name: "Rina Das", role: "Executive Member", tag: ec },
  { name: "Member Name", role: "Executive Member", tag: ec },
  { name: "Member Name", role: "Executive Member", tag: ec },
  { name: "Member Name", role: "Executive Member", tag: ec },
  { name: "Member Name", role: "Executive Member", tag: ec },
];

// MEMBER BENEFITS — photo 8:9 (800×900).
export const MB_IMG =
  "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 800 900'><defs><linearGradient id='g' x1='0' y1='0' x2='1' y2='1'><stop offset='0' stop-color='%2313294b'/><stop offset='1' stop-color='%231b6b5f'/></linearGradient></defs><rect width='800' height='900' fill='url(%23g)'/><text x='400' y='460' text-anchor='middle' font-family='sans-serif' font-size='40' fill='white' fill-opacity='.85'>Member photo 8:9</text></svg>";
export const MB_BADGE = ["Stronger network", "Brighter future"];
export const BENEFITS = [
  ["🪪", "Digital QR ID", "Verified everywhere"],
  ["🗳️", "Voting rights", "Shape the association"],
  ["🎓", "Training", "Workshops and courses"],
  ["🤝", "Networking", "Meet industry peers"],
  ["📜", "Certificates", "Verified credentials"],
  ["📇", "Directory listing", "Be found by members"],
];

// OUR PORTAL
export const PT_IMG =
  "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 600 700'><defs><linearGradient id='g' x1='0' y1='0' x2='1' y2='1'><stop offset='0' stop-color='%231c2f66'/><stop offset='1' stop-color='%232d6ab0'/></linearGradient></defs><rect width='600' height='700' fill='url(%23g)'/><text x='300' y='360' text-anchor='middle' font-family='sans-serif' font-size='36' fill='white' fill-opacity='.85'>Portal photo</text></svg>";
export const PORTALS = [
  ["👤", "Member Portal", "Your digital ID and dues", "Sign in to view your QR digital ID, certificates, payments and renewal status.", "Open portal", "/member"],
  ["🛡️", "Admin Portal", "Manage members and approvals", "Review applications, manage payments, events and content from one secure dashboard.", "Admin login", "/admin"],
  ["📝", "Apply Online", "Join in a few minutes", "Fill in the form, upload documents, pay securely and track your application online.", "Apply now", "/apply"],
];

// PARTNER ORGANIZATIONS — empty fields are hidden on the page.
export type Org = { name: string; icon: string; bg: string; img?: string; short: string; facts: [string, string][]; url?: string };
export const ORGS: Record<"cab" | "bitpfc", Org> = {
  cab: {
    name: "Cloud Association of Bangladesh",
    icon: "☁️",
    bg: "linear-gradient(135deg,#1c2f66,#2d6ab0)",
    short: "An association for the cloud computing community of Bangladesh, bringing professionals, companies and learners together around cloud technology.",
    facts: [],
  },
  bitpfc: {
    name: "Bangladesh ICT Professional Friends Club",
    icon: "🤝",
    bg: "linear-gradient(135deg,#0f4d44,#3aa38f)",
    short: "A professional community that brings IT and ICT professionals of Bangladesh together for networking, knowledge sharing and collaboration.",
    facts: [
      ["Founder president", "Saleh Mobin (as reported in 2023)"],
      ["Conference", "3rd IT Conference, 10 March 2023, Hotel Sarina, Banani, Dhaka"],
      ["Focus", "IT conferences and professional networking; supports the Smart Bangladesh 2041 vision"],
    ],
  },
};

export const initials = (n: string) =>
  n.replace(/^Dr\.? /, "").split(" ").map((w) => w[0]).join("");
