import Link from "next/link";

const GAL = ["#f47b20,#f59a23", "#1c4a8a,#2d6ab0", "#f59a23,#1f5fae", "#2d6ab0,#f47b20", "#13294b,#f47b20", "#f47b20,#2d6ab0"];

const Pic = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <rect x="3" y="4" width="18" height="16" rx="3" />
    <circle cx="9" cy="10" r="1.8" />
    <path d="M21 16l-5-5-8 9" />
  </svg>
);

export const LINKEDIN = "https://www.linkedin.com/company/data-center-association-of-bangladesh/";
export const FACEBOOK = "https://www.facebook.com/profile.php?id=61550878036822";
export const YOUTUBE = "https://www.youtube.com/@dcaban.org7";

type Contact = { address?: string | null; email?: string | null; phone?: string | null };

export function Footer({ logo = "/logo-white.png", settings = {} }: { logo?: string; settings?: Record<string, unknown> }) {
  const c = (settings.contact as Contact) || {};
  const linkedin = ((settings.social as Record<string, string>) || {}).linkedin || LINKEDIN;
  const facebook = ((settings.social as Record<string, string>) || {}).facebook || FACEBOOK;
  const youtube = ((settings.social as Record<string, string>) || {}).youtube || YOUTUBE;
  const { x } = (settings.social as Record<string, string>) || {};
  return (
    <footer>
      <div className="ft">
        <div className="ft-in ft-top">
          <div className="ft-g">
            <div className="ft-brand">
              <Link className="logo" href="/" aria-label="Bangladesh Data Center Association — Home">
                <img loading="lazy" decoding="async" src={logo} alt="Bangladesh Data Center Association" />
              </Link>
              <p>
                <b style={{ color: "#fff" }}>Data Center Association Bangladesh</b>
                <br />
                Connecting, verifying and representing professionals across Bangladesh.
              </p>
              <div className="ft-ct">
                <span>📍 {c.address || "Dhaka, Bangladesh"}</span>
                {c.email && <span>✉️ {c.email}</span>}
                {c.phone && <span>☎️ {c.phone}</span>}
                <a href={linkedin} target="_blank" rel="noopener" style={{ color: "#c4d4ee" }}>
                  in LinkedIn: Data Center Association of Bangladesh
                </a>
                <a href={facebook} target="_blank" rel="noopener" style={{ color: "#c4d4ee" }}>
                  f Facebook: Data Center Association of Bangladesh
                </a>
                <a href={youtube} target="_blank" rel="noopener" style={{ color: "#c4d4ee" }}>
                  ▶ YouTube: Data Center Association of Bangladesh
                </a>
                {x && (
                  <a href={x} target="_blank" rel="noopener" style={{ color: "#c4d4ee" }}>
                    𝕏 X: Data Center Association of Bangladesh
                  </a>
                )}
              </div>
            </div>
            <div>
              <h4>Organization</h4>
              <div className="ft-l">
                <Link href="/about">About</Link>
                <Link href="/leadership">Leadership</Link>
                <Link href="/committees">Committee</Link>
                <Link href="/cab">Cloud Association of Bangladesh</Link>
                <Link href="/bdictpfc">ICT Professional Friends Club</Link>
                <Link href="/news">News and notices</Link>
              </div>
            </div>
            <div>
              <h4>Membership</h4>
              <div className="ft-l">
                <Link href="/membership">Types and fees</Link>
                <Link href="/directory">Member directory</Link>
                <Link href="/apply">Apply online</Link>
                <Link href="/events">Events</Link>
              </div>
            </div>
            <div>
              <h4>Portals</h4>
              <div className="ft-l">
                <Link href="/member">Member portal</Link>
                <Link href="/admin">Admin portal</Link>
                <Link href="/platform">Online services</Link>
                <Link href="/contact">Contact</Link>
              </div>
              <Link className="ft-gal" href="/gallery" aria-label="Open gallery">
                <div className="gm">
                  {GAL.map((g) => (
                    <i key={g} style={{ background: `linear-gradient(135deg,${g})` }}>
                      <Pic />
                    </i>
                  ))}
                </div>
                <b>
                  Gallery <span aria-hidden="true">→</span>
                </b>
              </Link>
            </div>
          </div>
        </div>
        <div className="ft-bar">
          <div className="ft-in">
            <span>© 2026 Data Center Association Bangladesh (DCAB). All rights reserved.</span>
            <span>
              <Link href="/contact">Contact</Link>
              <Link href="/about">About</Link>
            </span>
          </div>
        </div>
      </div>
    </footer>
  );
}
