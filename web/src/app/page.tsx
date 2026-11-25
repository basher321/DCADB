import Link from "next/link";
import { HeroSlider } from "@/components/hero-slider";
import { IdCard } from "@/components/id-card";
import { LeadershipGrid } from "@/components/leadership";
import { EventGrid, MemberBenefits, StatsBar } from "@/components/sections";
import { Updates } from "@/components/updates";
import { EVENTS, NEWS, totalMembers } from "@/lib/data";

export default function Home() {
  return (
    <>
      <HeroSlider />
      <div className="bento" style={{ marginTop: 28 }}>
        <div className="card navy">
          <h1>Join once. Be verified everywhere.</h1>
          <p>Apply online, pay securely and receive a QR digital ID as soon as your application is approved.</p>
          <Link className="btn" href="/apply">
            Apply for membership
          </Link>
          <Link className="btn ghost" href="/membership">
            See membership types
          </Link>
        </div>
        <IdCard />
        <div className="card gcard">
          <div>
            <b>{totalMembers().toLocaleString("en-US")}</b>
            <span>Verified members</span>
          </div>
          <div>
            <b>14</b>
            <span>Committees</span>
          </div>
          <div>
            <b>48</b>
            <span>Events this year</span>
          </div>
          <div>
            <b>8</b>
            <span>Divisions</span>
          </div>
        </div>
      </div>
      <StatsBar />

      <div className="sec">
        <h2>Latest updates</h2>
        <p className="mute" style={{ marginBottom: 16 }}>
          Blogs, videos and posts from the association.
        </p>
        <Updates />
      </div>

      <div className="sec">
        <h2>Featured events</h2>
        <EventGrid events={EVENTS.slice(0, 3)} />
      </div>

      <div className="sec" style={{ textAlign: "center" }}>
        <h2>Meet our leadership</h2>
        <p className="mute" style={{ marginBottom: 22 }}>
          The people who guide the association.
        </p>
        <LeadershipGrid />
      </div>

      <MemberBenefits />

      <div className="sec">
        <h2>Announcements</h2>
        <div className="card">
          {NEWS.map((n) => (
            <div key={n.title} className="row" style={{ padding: "12px 0", borderBottom: "1px solid var(--line)" }}>
              <span>{n.title}</span>
              <span className="mute" style={{ whiteSpace: "nowrap" }}>
                {n.date}
              </span>
            </div>
          ))}
        </div>
      </div>
    </>
  );
}
