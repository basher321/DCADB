"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { NAV } from "@/lib/data";

export function Header() {
  const [navOpen, setNavOpen] = useState(false);
  const [acctOpen, setAcctOpen] = useState(false);
  const acct = useRef<HTMLDivElement>(null);
  const pathname = usePathname();

  // Close menus on navigation.
  useEffect(() => {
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
        <img src="/logo.png" alt="Bangladesh Data Center Association" />
      </Link>
      <button className="burger" aria-label="Menu" onClick={() => setNavOpen((o) => !o)}>
        ☰
      </button>
      <nav id="nv" aria-label="Main" className={navOpen ? "open" : ""}>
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
        <div className="ua-menu" role="menu">
          <Link className="g" href="/apply" role="menuitem">
            Join now
          </Link>
          <Link href="/member" role="menuitem">
            Member login
          </Link>
        </div>
      </div>
    </header>
  );
}
