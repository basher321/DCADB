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

export function StatsBar({ stats }: { stats: Stats }) {
  const T = stats.total;
  const cats = stats.by_category.filter((c) => c.count > 0 || stats.by_category.length <= 4);
  return (
    <section className="statsbar" aria-label="Membership statistics">
      <div className="sb-grid">
        <div className="sb-item">
          <span className="sb-dot" style={{ background: "var(--navy)" }} />
          <div>
            <div className="sb-num">{T.toLocaleString("en-US")}</div>
            <div className="sb-lbl">Total members</div>
          </div>
        </div>
        {cats.slice(0, 3).map((c, i) => (
          <div className="sb-item" key={c.code}>
            <span className="sb-dot" style={{ background: COLOURS[i] }} />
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
