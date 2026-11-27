// Navigation, component types and the few fixed defaults from the prototype (Reference.html).
// Live content comes from the DCAB API (src/lib/live.ts).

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

// HERO SLIDER — images or videos, 1840×690 (8:3). Videos play muted and advance when finished.
// Shown until the super admin adds banners in Settings > Home banners (brand colours, no placeholder text).
const banner = (a: string, b: string, text: string) =>
  `data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 1840 690'><defs><linearGradient id='g' x1='0' y1='0' x2='1' y2='1'><stop offset='0' stop-color='%23${a}'/><stop offset='1' stop-color='%23${b}'/></linearGradient></defs><rect width='1840' height='690' fill='url(%23g)'/><text x='920' y='370' text-anchor='middle' font-family='sans-serif' font-size='64' font-weight='700' fill='white' fill-opacity='.92'>${text}</text></svg>`;
export type Slide = { type: "image" | "video"; src: string; href?: string; poster?: string };
export const SLIDES: Slide[] = [
  { type: "image", src: banner("13294b", "2d6ab0", "Data Center Association of Bangladesh") },
  { type: "image", src: banner("f47b20", "f59a23", "Connecting data centers across Bangladesh") },
  { type: "image", src: banner("1c2f66", "1f5fae", "Join once. Be verified everywhere.") },
];

// LATEST UPDATES — poster 4:5 (800×1000). A Video with `video` set opens in a popup.
const poster = (a: string, b: string, label: string) =>
  `data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 800 1000'><defs><linearGradient id='g' x1='0' y1='0' x2='1' y2='1'><stop offset='0' stop-color='%23${a}'/><stop offset='1' stop-color='%23${b}'/></linearGradient></defs><rect width='800' height='1000' fill='url(%23g)'/><text x='400' y='510' text-anchor='middle' font-family='sans-serif' font-size='44' fill='white' fill-opacity='.85'>${label}</text></svg>`;
export type Update = { kind: "Blog" | "Video" | "Post"; img: string; title: string; date: string; href: string; video?: string };
// LEADERSHIP — 10 people shown as a pyramid: 1 + 2 + 3 + 4.
export type Leader = { name: string; role: string; img?: string; tag?: string; bio?: string; email?: string; phone?: string };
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
