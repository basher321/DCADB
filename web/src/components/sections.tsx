import Link from "next/link";
import { BENEFITS, EVENTS, MB_BADGE, MB_IMG, MEMBER_COUNTS, PORTALS, PT_IMG, totalMembers, type Ev } from "@/lib/data";
import { ToastButton } from "./toast";

export const PageHead = ({ title, sub, logo = false }: { title: string; sub: string; logo?: boolean }) => (
  <div className="ph">
    {logo && <img className="ph-logo" src="/logo.png" alt="DCAB logo" />}
    <h1>{title}</h1>
    <p>{sub}</p>
  </div>
);

export function StatsBar() {
  const T = totalMembers();
  const it: [string, number, string][] = [
    ["Total members", T, "var(--navy)"],
    ["Life members", MEMBER_COUNTS.life, "var(--am)"],
    ["Professional members", MEMBER_COUNTS.pro, "var(--g)"],
    ["General members", MEMBER_COUNTS.gen, "#5b7bb8"],
  ];
  return (
    <section className="statsbar" aria-label="Membership statistics">
      <div className="sb-grid">
        {it.map((x, i) => (
          <div className="sb-item" key={x[0]}>
            <span className="sb-dot" style={{ background: x[2] }} />
            <div>
              <div className="sb-num">{x[1].toLocaleString("en-US")}</div>
              <div className="sb-lbl">{x[0]}</div>
            </div>
            {i > 0 && <span className="sb-pct">{Math.round((x[1] / T) * 100)}%</span>}
          </div>
        ))}
      </div>
      <div className="sb-bar" role="img" aria-label="Share of life, professional and general members">
        {it.slice(1).map((x) => (
          <i key={x[0]} style={{ width: `${(x[1] / T) * 100}%`, background: x[2] }} />
        ))}
      </div>
    </section>
  );
}

export const EventCard = ({ e }: { e: Ev }) => (
  <div className="card sm" style={{ display: "flex", gap: 14 }}>
    <div className="date">
      {e.day}
      <small>{e.mon}</small>
    </div>
    <div>
      <b>{e.title}</b>
      <div className="mute" style={{ fontSize: 14 }}>
        {e.where}
      </div>
      <ToastButton msg={`Registered for ${e.title}`} style={{ marginTop: 8 }}>
        Register
      </ToastButton>
    </div>
  </div>
);

export const EventGrid = ({ events = EVENTS, cols = "g3" }: { events?: Ev[]; cols?: string }) => (
  <div className={`grid ${cols}`}>
    {events.map((e) => (
      <EventCard key={e.title} e={e} />
    ))}
  </div>
);

export const MemberBenefits = () => (
  <div className="sec">
    <div className="mb">
      <div className="mb-img">
        <img src={MB_IMG} alt="Member benefits" loading="lazy" />
        <div className="mb-fl">
          <i>✨</i>
          <span style={{ fontSize: 13, color: "var(--navy)", margin: 0 }}>
            {MB_BADGE[0]}
            <br />
            {MB_BADGE[1]}
          </span>
        </div>
      </div>
      <div className="mb-body">
        <h2>
          Member <em>Benefits</em>
        </h2>
        <p>Join DCAB and get access to recognition, learning and a trusted professional network, all in one membership.</p>
        <div className="mb-g">
          {BENEFITS.map((b) => (
            <div className="mb-c" key={b[1]}>
              <i>{b[0]}</i>
              <div>
                <b>{b[1]}</b>
                <span>{b[2]}</span>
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

export const PortalSection = () => (
  <section id="portal" aria-label="Our portal">
    <h2>Our Portal</h2>
    <p>One place for members and administrators.</p>
    <div className="pt">
      <div className="pt-img">
        <img src={PT_IMG} alt="Our portal" loading="lazy" />
      </div>
      {PORTALS.map((c) => (
        <div className="pt-c" key={c[1]}>
          <div className="pt-i">{c[0]}</div>
          <h3>{c[1]}</h3>
          <div className="pt-s">{c[2]}</div>
          <p>{c[3]}</p>
          <Link className="pt-b" href={c[5]}>
            {c[4]} →
          </Link>
        </div>
      ))}
    </div>
  </section>
);
