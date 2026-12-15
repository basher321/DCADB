// Public data from the DCAB API, fetched on the server and cached for about a minute (news and notices: seconds) ("use cache" +
// cacheLife("minutes")). A failed request gives an empty result, so a page still renders.
import { cacheLife } from "next/cache";
import { API_URL } from "./api";
import type { Leader as LeaderCard, Slide as SlideCard, Update } from "./data";

/** Media and file paths from the API (/v1/media/...) become absolute URLs on api.dcaban.org. */
export const abs = (u: string | null | undefined): string | null =>
  !u ? null : u.startsWith("/") ? `${API_URL}${u}` : u;

/** News and notices refresh within seconds of Publish; still prerendered (expire >= 5 min, stale >= 30 s). */
export const POSTS_LIFE = { stale: 30, revalidate: 5, expire: 3600 };

async function get<T>(path: string, fallback: T, fresh = false): Promise<T> {
  "use cache";
  if (fresh) cacheLife(POSTS_LIFE);
  else cacheLife("minutes");
  try {
    const res = await fetch(`${API_URL}${path}`, { headers: { Accept: "application/json" } });
    if (!res.ok) return fallback;
    return (await res.json()) as T;
  } catch {
    return fallback;
  }
}

export type Slide = { kind: string; media_url: string | null; poster_url: string | null; link_url: string | null; alt_text: string };
export type Post = {
  slug: string; kind: string; title: string; summary: string | null; video_url: string | null; link_url: string | null;
  is_pinned: boolean; published_at: string; poster_url: string | null; poster_alt_text: string | null;
  video_media_url: string | null; attachment_url: string | null; body_html: string | null;
};
export type Stats = { total: number; by_category: { code: string; name: string; count: number; percent: number }[] };
export type Category = {
  code: string; name: string; description: string | null; eligibility_note: string | null; billing: string;
  fee_poisha: number; fee_display: string; benefits: unknown[]; has_voting_rights: boolean;
};
export type Leader = {
  id: string; full_name: string; position: string; position_label: string; designation: string | null; bio: string | null;
  public_email: string | null; public_phone: string | null; photo_url: string | null; initials: string;
};
export type Event = {
  id: string; slug: string; title: string; summary: string | null; kind: string; audience: string; mode: string;
  city: string | null; venue_name: string | null; starts_at: string; ends_at: string; fee_member_poisha: number;
  fee_public_poisha: number | null; fee_display: string; seats_left: number | null; cover_url: string | null;
  is_featured: boolean; status: string; registration_open: boolean; registration_reason: string | null;
};
export type Course = {
  id: string; slug: string; title: string; summary: string | null; cpd_points: number; duration_text: string | null;
  mode: string; starts_on: string | null; ends_on: string | null; fee_display: string; seats_left: number | null;
  cover_url: string | null; status: string; members_only: boolean;
};
export type Committee = { slug: string; name: string; kind: string; division: string | null; description: string | null };
export type GalleryItem = { id: string; category: string; title: string; kind: string; media_url: string | null; alt_text: string | null };
export type Partner = { name: string; tier: string; logo_url: string | null; website_url: string | null };
export type Publication = {
  slug: string; kind: string; title: string; issue_label: string | null; published_on: string | null;
  cover_url: string | null; access: string; pdf_url: string;
};
export type Page = { slug: string; title: string; summary: string | null; body_html: string };
export type PartnerOrg = {
  slug: string; name: string; icon: string | null; accent: string; image_url: string | null; short_text: string;
  facts: unknown[]; website_url: string | null;
};
type Paged<T> = { items: T[]; total: number };

export const getSettings = () => get<Record<string, unknown>>("/v1/settings/public", {});
export const getSlides = () => get<Slide[]>("/v1/hero-slides", []);
export const getLatestUpdates = () => get<Post[]>("/v1/latest-updates", [], true);
export const getAnnouncements = () => get<Post[]>("/v1/announcements", [], true);
export const getPosts = () => get<Paged<Post>>("/v1/posts?limit=50", { items: [], total: 0 }, true);
export const getStats = () => get<Stats>("/v1/membership/stats", { total: 0, by_category: [] });
export const getCategories = () => get<Category[]>("/v1/membership/categories", []);
export const getLeaders = () => get<Leader[]>("/v1/leadership", []);
export const getEvents = (when: "upcoming" | "past" = "upcoming") =>
  get<Paged<Event>>(`/v1/events?when=${when}&limit=50`, { items: [], total: 0 });
export const getFeaturedEvents = () => get<Event[]>("/v1/events/featured", []);
export const getCourses = () => get<Paged<Course>>("/v1/training?limit=50", { items: [], total: 0 });
export const getCommittees = () => get<Committee[]>("/v1/committees", []);
export const getGallery = () => get<GalleryItem[]>("/v1/gallery", []);
export const getPartners = () => get<Partner[]>("/v1/partners", []);
export const getPublications = () => get<Publication[]>("/v1/publications", []);
export const getPage = (slug: string) => get<Page | null>(`/v1/pages/${encodeURIComponent(slug)}`, null);
export const getPartnerOrg = (slug: string) => get<PartnerOrg | null>(`/v1/partner-organizations/${encodeURIComponent(slug)}`, null);

/** Text setting from /v1/settings/public (empty string when missing). */
export const str = (s: Record<string, unknown>, key: string): string => {
  const v = s[key];
  return typeof v === "string" ? v : "";
};

const DHAKA: Intl.DateTimeFormatOptions = { timeZone: "Asia/Dhaka" };
export const fmtDate = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleDateString("en-GB", { ...DHAKA, day: "2-digit", month: "short", year: "numeric" }) : "";
export const dayMon = (iso: string) => {
  const d = new Date(iso);
  return {
    day: d.toLocaleDateString("en-GB", { ...DHAKA, day: "2-digit" }),
    mon: d.toLocaleDateString("en-GB", { ...DHAKA, month: "short" }),
  };
};

// --- API shapes -> the prototype's component shapes ---------------------------------------------------------------

export const toSlides = (rows: Slide[]): SlideCard[] =>
  rows
    .filter((r) => r.media_url)
    .map((r) => ({
      type: r.kind === "video" ? "video" : "image",
      src: abs(r.media_url)!,
      poster: abs(r.poster_url) || undefined,
      href: r.link_url || undefined,
    }));

const KIND: Record<string, Update["kind"]> = { blog: "Blog", video: "Video" };
export const toUpdates = (rows: Post[]): Update[] =>
  rows.map((p) => ({
    kind: KIND[p.kind] || "Post",
    img: abs(p.poster_url) || undefined,
    title: p.title,
    date: fmtDate(p.published_at),
    href: p.link_url || `/news/${p.slug}`,
    video: abs(p.video_media_url) || p.video_url || undefined,
  }));

export const toLeaders = (rows: Leader[]): LeaderCard[] =>
  rows.map((l) => ({
    name: l.full_name,
    role: l.position_label,
    img: abs(l.photo_url) || undefined,
    tag: l.designation || undefined,
    bio: l.bio || undefined,
    email: l.public_email || undefined,
    phone: l.public_phone || undefined,
  }));

/** Committee positions in website rank order, with the labels the API gives (dcab.committee_public_v). */
const POSITION_ORDER: [string, string][] = [
  ["founder_president", "Founder & President"],
  ["sr_vice_president", "Sr. Vice President"],
  ["vice_president", "Vice President"],
  ["vice_president_general_secretary", "Vice President & General Secretary"],
  ["director", "Director"],
  ["head_regulatory_compliance", "Head of Regulatory and Compliance"],
  ["adviser", "Advisor"],
  ["general_secretary", "General Secretary"],
  ["joint_secretary", "Joint Secretary"],
  ["treasurer", "Treasurer"],
  ["executive_member", "Executive Member"],
  ["founding_member", "Founding Members"],
  ["digital_marketing", "Digital Marketing"],
  ["lifetime_general_member", "Lifetime General Member"],
  ["convener", "Convener"],
  ["member", "Member"],
];

/** BE-13: the leadership cards plus one empty card (placeholder image, position name) for each position the admin
 *  selected (setting leadership.placeholder_positions) that nobody holds, in rank order. */
const PLACEHOLDER = "/leader-placeholder.svg";
/** Owner 2026-11-29: positions the Leadership page always shows (an empty card when nobody holds them; the
 *  placeholder image when the holder has no photo), and the panel heading they are grouped under. */
const ALWAYS: Record<string, string> = {
  vice_president: "Vice President",
  general_secretary: "Secretarial Panel",
  joint_secretary: "Secretarial Panel",
};

export const toLeadersWithEmpty = (rows: Leader[], settings: Record<string, unknown>): LeaderCard[] => {
  const v = settings["leadership.placeholder_positions"];
  const picked = Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : [];
  const known = new Set(POSITION_ORDER.map(([k]) => k));
  const out: LeaderCard[] = [];
  for (const [code, label] of POSITION_ORDER) {
    const held = rows.filter((r) => r.position === code);
    const group = ALWAYS[code];
    if (held.length)
      out.push(...toLeaders(held).map((l) => (group ? { ...l, group, img: l.img || PLACEHOLDER } : l)));
    else if (group || picked.includes(code)) out.push({ name: "", role: label, img: PLACEHOLDER, empty: true, group });
  }
  return [...out, ...toLeaders(rows.filter((r) => !known.has(r.position)))];
};
