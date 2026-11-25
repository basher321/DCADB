import Link from "next/link";

export function Footer() {
  return (
    <footer>
      <div className="ft">
        <div className="ft-g">
          <div className="ft-brand">
            <Link className="logo" href="/" aria-label="Bangladesh Data Center Association — Home">
              <img src="/logo-white.png" alt="Bangladesh Data Center Association" />
            </Link>
            <p>
              <b style={{ color: "#fff" }}>Data Center Association Bangladesh</b>
              <br />
              Connecting, verifying and representing professionals across Bangladesh.
            </p>
            <div className="ft-ct">
              <span>📍 Dhaka, Bangladesh</span>
              <span>✉️ info@dcaban.org</span>
            </div>
          </div>
          <div>
            <h4>Organization</h4>
            <div className="ft-l">
              <Link href="/about">About</Link>
              <Link href="/leadership">Leadership</Link>
              <Link href="/committees">Committees</Link>
              <Link href="/cab">Cloud Association of Bangladesh</Link>
              <Link href="/bitpfc">ICT Professional Friends Club</Link>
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
          </div>
        </div>
        <div className="ft-bar">
          <span>© 2026 Data Center Association Bangladesh (DCAB). All rights reserved.</span>
          <span>
            <Link href="/contact">Contact</Link>
            <Link href="/about">About</Link>
          </span>
        </div>
      </div>
    </footer>
  );
}
