import Link from "next/link";
import { HeroSlider } from "@/components/hero-slider";
import { HomeIdCard } from "@/components/id-card";
import { LeadershipGrid } from "@/components/leadership";
import { Empty, EventGrid, MemberBenefits, StatsBar } from "@/components/sections";
import { Updates } from "@/components/updates";
import {
  abs,
  fmtDate,
  getAnnouncements,
  getCommittees,
  getEvents,
  getFeaturedEvents,
  getLatestUpdates,
  getLeaders,
  getSettings,
  getSlides,
  getStats,
  str,
  toLeaders,
  toSlides,
  toUpdates,
} from "@/lib/live";

export default async function Home() {
  const [slides, stats, updates, featured, upcoming, leaders, news, committees, settings] = await Promise.all([
    getSlides(),
    getStats(),
    getLatestUpdates(),
    getFeaturedEvents(),
    getEvents("upcoming"),
    getLeaders(),
    getAnnouncements(),
    getCommittees(),
    getSettings(),
  ]);
  const events = (featured.length ? featured : upcoming.items).slice(0, 3);
  return (
    <>
      <HeroSlider slides={toSlides(slides)} />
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
        <HomeIdCard sample={settings["home.sample_id_card"]} />
        <div className="card gcard">
          <div>
            <b>{stats.total.toLocaleString("en-US")}</b>
            <span>Verified members</span>
          </div>
          <div>
            <b>{committees.length}</b>
            <span>Committee</span>
          </div>
          <div>
            <b>{upcoming.total}</b>
            <span>Upcoming events</span>
          </div>
          <div>
            <b>8</b>
            <span>Divisions</span>
          </div>
        </div>
      </div>
      <StatsBar
        stats={stats}
        images={{
          total: abs(str(settings, "home.stats_total_image")),
          total_2: abs(str(settings, "home.stats_total_image_2")),
          student: abs(str(settings, "home.stats_student_image")),
          student_2: abs(str(settings, "home.stats_student_image_2")),
          professional: abs(str(settings, "home.stats_professional_image")),
          professional_2: abs(str(settings, "home.stats_professional_image_2")),
        }}
      />

      <div className="sec">
        <h2>Latest updates</h2>
        <p className="mute" style={{ marginBottom: 16 }}>
          Blogs, videos and posts from the association.
        </p>
        <Updates items={toUpdates(updates)} />
      </div>

      <div className="sec">
        <h2>Featured events</h2>
        <EventGrid events={events} />
      </div>

      <div className="sec" style={{ textAlign: "center" }}>
        <h2>Meet our leadership</h2>
        <p className="mute" style={{ marginBottom: 22 }}>
          The people who guide the association.
        </p>
        <LeadershipGrid leaders={toLeaders(leaders)} />
      </div>

      <MemberBenefits benefits={settings["home.member_benefits"]} badge={settings["home.member_benefits_badge"]} image={abs(str(settings, "home.member_benefits_image"))} />

      <div className="sec">
        <h2>Announcements</h2>
        {news.length ? (
          <div className="card">
            {news.map((n) => (
              <Link key={n.slug} href={`/news/${n.slug}`} className="row" style={{ padding: "12px 0", borderBottom: "1px solid var(--line)" }}>
                <span>{n.title}</span>
                <span className="mute" style={{ whiteSpace: "nowrap" }}>
                  {fmtDate(n.published_at)}
                </span>
              </Link>
            ))}
          </div>
        ) : (
          <Empty>No announcements yet.</Empty>
        )}
      </div>
    </>
  );
}
