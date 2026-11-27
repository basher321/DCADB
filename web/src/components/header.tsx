"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { api, getMe, type Me } from "@/lib/api";
import { NAV } from "@/lib/data";

export function Header({ logo = "/logo.png" }: { logo?: string }) {
  const [me, setMe] = useState<Me | null>(null);
  useEffect(() => {
    getMe().then(setMe).catch(() => setMe(null));
  }, []);
  const [navOpen, setNavOpen] = useState(false);
  const [acctOpen, setAcctOpen] = useState(false);
  const acct = useRef<HTMLDivElement>(null);
  const pathname = usePathname();

  // Close menus on navigation.
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- closing menus is the intended effect of navigation
    setNavOpen(false);
    setAcctOpen(false);
  }, [pathname]);

  useEffect(() => {
    const click = (e: MouseEvent) => {
      if (acct.current && !acct.current.contains(e.target as Node)) setAcctOpen(false);
    };
    const key = (e: KeyboardEvent) => e.key === "Escape" && setAcctOpen(false);
    document.addEventListener("click", click);
    document.addEventListener("keydown", key);
    return () => {
      document.removeEventListener("click", click);
      document.removeEventListener("keydown", key);
    };
  }, []);

  return (
    <header>
      <Link className="logo" href="/" aria-label="Bangladesh Data Center Association — Home">
        <img src={logo} alt="Bangladesh Data Center Association" />
      </Link>
      <button className="burger" aria-label="Menu" onClick={() => setNavOpen((o) => !o)}>
        ☰
      </button>
      <nav
        id="nv"
        aria-label="Main"
        className={navOpen ? "open" : ""}
        onClick={(e) => {
          // Close the menu as soon as a link is tapped, not only after the next page has loaded.
          if ((e.target as HTMLElement).closest("a")) {
            setNavOpen(false);
            (document.activeElement as HTMLElement | null)?.blur();
          }
        }}
      >
        <Link href="/">Home</Link>
        {NAV.map((n) => (
          <div className="dd" key={n.label}>
            <button type="button">{n.label} ▾</button>
            <div className="menu">
              {n.links.map((l) => (
                <Link key={l.href} href={l.href}>
                  {l.label}
                </Link>
              ))}
            </div>
          </div>
        ))}
        <Link href="/contact">Contact</Link>
      </nav>
      <div className={"act" + (acctOpen ? " open" : "")} id="act" ref={acct}>
        <button
          className="ua"
          aria-label="Account menu"
          aria-haspopup="true"
          aria-expanded={acctOpen}
          onClick={(e) => {
            e.stopPropagation();
            setAcctOpen((o) => !o);
          }}
        >
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <circle cx="12" cy="8" r="4" />
            <path d="M4 21c0-4.2 3.6-7 8-7s8 2.8 8 7" />
          </svg>
        </button>
        <div className="ua-menu" role="menu" onClick={(e) => (e.target as HTMLElement).closest("a") && setAcctOpen(false)}>
          {me ? (
            <>
              <span className="mute" style={{ display: "block", padding: "6px 12px", fontSize: 13 }}>
                {me.full_name}
              </span>
              {me.role === "member" ? (
                <Link className="g" href="/member" role="menuitem">
                  My portal
                </Link>
              ) : (
                <Link className="g" href="/admin" role="menuitem">
                  Admin portal
                </Link>
              )}
              {me.role === "super_admin" && (
                <Link href="/admin/settings" role="menuitem">
                  Settings
                </Link>
              )}
              <a
                href="#"
                role="menuitem"
                onClick={async (e) => {
                  e.preventDefault();
                  await api("/v1/auth/logout", { method: "POST" }).catch(() => null);
                  window.location.href = "/";
                }}
              >
                Sign out
              </a>
            </>
          ) : (
            <>
              <Link className="g" href="/apply" role="menuitem">
                Join now
              </Link>
              <Link href="/login" role="menuitem">
                Member login
              </Link>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
