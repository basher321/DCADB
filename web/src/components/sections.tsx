import Link from "next/link";
import { BENEFITS, MB_BADGE, PORTALS } from "@/lib/data";
import { dayMon, type Event, type Stats } from "@/lib/live";
import { RegisterButton } from "./actions";

export const PageHead = ({ title, sub, logo = false }: { title: string; sub: string; logo?: boolean }) => (
  <div className="ph">
    {logo && <img className="ph-logo" src="/logo.png" alt="DCAB logo" />}
    <h1>{title}</h1>
    <p>{sub}</p>
  </div>
);

export const Empty = ({ children }: { children: React.ReactNode }) => <div className="card empty">{children}</div>;

const COLOURS = ["var(--am)", "var(--g)", "#5b7bb8", "var(--o)", "var(--b)"];

type Look = { skin: string; hair: string; top?: string; long?: boolean; glasses?: boolean };

/** Head-and-shoulders avatar: a student wears a hoodie, a professional a suit coat, shirt and tie. */
function Person({ id, suit, skin, hair, top = "#2f7d62", long = false, glasses = false }: Look & { id: string; suit: boolean }) {
  return (
    <svg viewBox="0 0 48 48" width="44" height="44" aria-hidden="true">
      <defs>
        <clipPath id={id}>
          <circle cx="24" cy="24" r="24" />
        </clipPath>
      </defs>
      <g clipPath={`url(#${id})`}>
        <circle cx="24" cy="24" r="24" fill={suit ? "#e4eaf5" : "#fbeedd"} />
        <g transform="translate(24 50) scale(1.2) translate(-24 -50)">
        {long && <path d="M14.5 22 Q13 9 24 9 Q35 9 33.5 22 L35 38 L13 38 Z" fill={hair} />}
        <rect x="20.5" y="27" width="7" height="9" rx="2" fill={skin} />
        <rect x="20.5" y="29" width="7" height="3" fill="#000" opacity=".12" />
        {suit ? (
          <>
            <path d="M5 52 C5 40 12 35.5 24 35.5 C36 35.5 43 40 43 52 Z" fill="#1d2b47" />
            <path d="M18.5 35.8 L24 49 L29.5 35.8 Z" fill="#fff" />
            <path d="M18.5 35.8 L24 41 L21.3 43.5 Z M29.5 35.8 L24 41 L26.7 43.5 Z" fill="#e9edf3" />
            <path d="M22.6 39.6 L25.4 39.6 L24.9 41.6 L23.1 41.6 Z" fill="#a8322a" />
            <path d="M23.1 41.6 L24.9 41.6 L26 49 L24 51 L22 49 Z" fill="#b83b31" />
            <path d="M18.5 35.8 L24 49 L19.6 43 L16 37.6 Z M29.5 35.8 L24 49 L28.4 43 L32 37.6 Z" fill="#14203a" />
          </>
        ) : (
          <>
            <path d="M5 52 C5 40 12 35.5 24 35.5 C36 35.5 43 40 43 52 Z" fill={top} />
            <path d="M16.5 36.8 Q24 44 31.5 36.8 Q24 40.5 16.5 36.8 Z" fill="#000" opacity=".22" />
            <path d="M21.5 40 V45.5 M26.5 40 V45.5" stroke="#fff" strokeWidth="1.1" strokeLinecap="round" opacity=".85" />
          </>
        )}
        <circle cx="16" cy="22.5" r="2" fill={skin} />
        <circle cx="32" cy="22.5" r="2" fill={skin} />
        <ellipse cx="24" cy="21.5" rx="8" ry="9" fill={skin} />
        <path d="M15.8 21 Q15 11.5 24 11.5 Q33 11.5 32.2 21 Q30.5 16 25.5 15.6 Q20 15.2 15.8 21 Z" fill={hair} />
        <path d="M19.3 19.4 H21.7 M26.3 19.4 H28.7" stroke={hair} strokeWidth="1" strokeLinecap="round" />
        <circle cx="20.5" cy="21.8" r="0.95" fill="#1f1f1f" />
        <circle cx="27.5" cy="21.8" r="0.95" fill="#1f1f1f" />
        {glasses && (
          <g fill="none" stroke="#2b2b2b" strokeWidth=".8">
            <rect x="17.8" y="19.9" width="5.4" height="3.9" rx="1.6" />
            <rect x="24.8" y="19.9" width="5.4" height="3.9" rx="1.6" />
            <path d="M23.2 21.6 H24.8" />
          </g>
        )}
        <path d="M21.6 25.6 Q24 27.2 26.4 25.6" fill="none" stroke="#8a4a3a" strokeWidth=".9" strokeLinecap="round" />
        </g>
      </g>
    </svg>
  );
}

const STUDENT_A: Look = { skin: "#e3b08b", hair: "#2a1c14", top: "#2f7d62" };
const STUDENT_B: Look = { skin: "#c98c63", hair: "#1a1a1a", top: "#d9822b", long: true, glasses: true };
const PRO_A: Look = { skin: "#d6a07a", hair: "#1a1a1a" };
const PRO_B: Look = { skin: "#b97d57", hair: "#3a281c", long: true };

/** image: one uploaded picture in place of both figures; slots: one uploaded picture per figure. */
const People = ({ tile, list, image, slots }: { tile: string; list: [Look, boolean][]; image?: string | null; slots?: (string | null | undefined)[] }) => (
  <span className="sb-people">
    {image ? (
      <img loading="lazy" decoding="async" src={image} alt="" width={44} height={44} />
    ) : (
      list.map(([look, suit], i) =>
        slots?.[i] ? (
          <img key={i} loading="lazy" decoding="async" src={slots[i] as string} alt="" width={44} height={44} />
        ) : (
          <Person key={i} id={`sbp-${tile}-${i}`} suit={suit} {...look} />
        ),
      )
    )}
  </span>
);

const PEOPLE: Record<string, [Look, boolean][]> = {
  total: [[STUDENT_A, false], [PRO_A, true]],
  student: [[STUDENT_A, false], [STUDENT_B, false]],
  professional: [[PRO_A, true], [PRO_B, true]],
};

export function StatsBar({ stats, images = {} }: { stats: Stats; images?: Record<string, string | null> }) {
  const T = stats.total;
  const student = stats.by_category.find((c) => c.code === "student");
  const students = student?.count ?? 0;
  const cats = [
    { code: "student", name: "Students", count: students },
    { code: "professional", name: "Professionals", count: T - students },
  ].map((c) => ({ ...c, percent: T > 0 ? (c.count * 100) / T : 0 }));
  return (
    <section className="statsbar" aria-label="Membership statistics">
      <div className="sb-grid">
        <div className="sb-item">
          <span className="sb-dot" style={{ background: "var(--navy)" }} />
          <People tile="total" list={PEOPLE.total} slots={[images.total, images.total_2]} />
          <div>
            <div className="sb-num">{T.toLocaleString("en-US")}</div>
            <div className="sb-lbl">Total members</div>
          </div>
        </div>
        {cats.slice(0, 3).map((c, i) => (
          <div className="sb-item" key={c.code}>
            <span className="sb-dot" style={{ background: COLOURS[i] }} />
            <People tile={c.code} list={PEOPLE[c.code]} slots={[images[c.code], images[`${c.code}_2`]]} />
            <div>
              <div className="sb-num">{c.count.toLocaleString("en-US")}</div>
              <div className="sb-lbl">{c.name}</div>
            </div>
            {T > 0 && <span className="sb-pct">{Math.round(c.percent)}%</span>}
          </div>
        ))}
      </div>
      <div className="sb-bar" role="img" aria-label="Share of members by category">
        {T > 0 &&
          cats.map((c, i) => <i key={c.code} style={{ width: `${(c.count / T) * 100}%`, background: COLOURS[i % COLOURS.length] }} />)}
      </div>
    </section>
  );
}

const where = (e: Event) =>
  [e.mode === "online" ? "Online" : e.city || e.venue_name, e.audience === "members_only" ? "Members only" : null, e.fee_display]
    .filter(Boolean)
    .join(" · ");

export const EventCard = ({ e }: { e: Event }) => {
  const { day, mon } = dayMon(e.starts_at);
  return (
    <div className="card sm" style={{ display: "flex", gap: 14 }}>
      <div className="date">
        {day}
        <small>{mon}</small>
      </div>
      <div>
        <b>{e.title}</b>
        <div className="mute" style={{ fontSize: 14 }}>
          {where(e)}
        </div>
        {e.registration_open ? (
          <RegisterButton slug={e.slug} title={e.title} />
        ) : (
          e.registration_reason && (
            <div className="mute" style={{ fontSize: 13, marginTop: 8 }}>
              {e.registration_reason}
            </div>
          )
        )}
      </div>
    </div>
  );
};

export const EventGrid = ({ events, cols = "g3" }: { events: Event[]; cols?: string }) =>
  events.length ? (
    <div className={`grid ${cols}`}>
      {events.map((e) => (
        <EventCard key={e.id} e={e} />
      ))}
    </div>
  ) : (
    <Empty>No upcoming events right now. Please check back soon.</Empty>
  );

type Benefit = { icon?: string; title: string; text?: string };

/** BE-20: the picture is the Settings > Home page "Member benefits picture"; without one the section is text only. */
export const MemberBenefits = ({ benefits, badge, image }: { benefits?: unknown; badge?: unknown; image?: string | null }) => {
  const list: Benefit[] = Array.isArray(benefits) && benefits.length
    ? (benefits as Benefit[])
    : BENEFITS.map(([icon, title, text]) => ({ icon, title, text }));
  const b = Array.isArray(badge) && badge.length ? (badge as string[]) : MB_BADGE;
  return (
    <div className="sec">
      <div className={"mb" + (image ? "" : " noimg")}>
        {image && (
          <div className="mb-img">
            <img src={image} alt="Member benefits" loading="lazy" />
            {b.length > 0 && (
              <div className="mb-fl">
                <i>✨</i>
                <span style={{ fontSize: 13, color: "var(--navy)", margin: 0 }}>
                  {b[0]}
                  {b[1] && <br />}
                  {b[1]}
                </span>
              </div>
            )}
          </div>
        )}
        <div className="mb-body">
          <h2>
            Member <em>Benefits</em>
          </h2>
          <p>Join DCAB and get access to recognition, learning and a trusted professional network, all in one membership.</p>
          <div className="mb-g">
            {list.map((x) => (
              <div className="mb-c" key={x.title}>
                <i>{x.icon}</i>
                <div>
                  <b>{x.title}</b>
                  <span>{x.text}</span>
                </div>
              </div>
            ))}
          </div>
          <Link className="btn g mb-cta" href="/membership">
            See membership types
          </Link>
        </div>
      </div>
    </div>
  );
};

type Portal = { icon?: string; title: string; subtitle?: string; text?: string; button?: string; href?: string };

/** BE-20: the picture is the Settings > Home page "Portal picture"; without one only the cards show. */
export const PortalSection = ({ portals, image }: { portals?: unknown; image?: string | null }) => {
  const list: Portal[] = Array.isArray(portals) && portals.length
    ? (portals as Portal[])
    : PORTALS.map(([icon, title, subtitle, text, button, href]) => ({ icon, title, subtitle, text, button, href }));
  return (
    <section id="portal" aria-label="Our portal">
      <h2>Our Portal</h2>
      <p>One place for members and administrators.</p>
      <div className={"pt" + (image ? "" : " noimg")}>
        {image && (
          <div className="pt-img">
            <img src={image} alt="Our portal" loading="lazy" />
          </div>
        )}
        {list.map((c) => (
          <div className="pt-c" key={c.title}>
            <div className="pt-i">{c.icon}</div>
            <h3>{c.title}</h3>
            <div className="pt-s">{c.subtitle}</div>
            <p>{c.text}</p>
            <Link className="pt-b" href={c.href || "/"}>
              {c.button} →
            </Link>
          </div>
        ))}
      </div>
    </section>
  );
};
