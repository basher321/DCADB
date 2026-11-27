"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { getMe, queryParam, type Me } from "@/lib/api";
import { EventsTab } from "./events-tab";
import { GalleryTab } from "./gallery-tab";
import { PartnersTab } from "./partners-tab";
import { PostsTab } from "./posts-tab";
import { PubsTab } from "./pubs-tab";
import { TypesTab } from "./types-tab";

const TABS = ["Membership types", "Events", "News and notices", "Publications", "Gallery", "Partners"] as const;
type Tab = (typeof TABS)[number];
const SLUG: Record<Tab, string> = { "Membership types": "types", Events: "events", "News and notices": "news", Publications: "publications", Gallery: "gallery", Partners: "partners" };
const STAFF: Me["role"][] = ["admin", "super_admin", "content_editor"];

export function ContentForm() {
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const [tab, setTab] = useState<Tab>("Events");
  useEffect(() => {
    getMe()
      .then((m) => {
        setMe(m);
        const want = TABS.find((t) => SLUG[t] === queryParam("tab"));
        const admin = m?.role === "admin" || m?.role === "super_admin";
        if (want && (want !== "Membership types" || admin)) setTab(want);
        else if (admin) setTab("Membership types");
      })
      .catch(() => setMe(null));
  }, []);

  if (me === undefined) return <div className="card">Loading…</div>;
  if (!me || !STAFF.includes(me.role))
    return (
      <div className="card">
        {me ? "This page is for admins and content editors." : "Please sign in with a staff account."}{" "}
        {!me && <Link href="/staff?next=/admin/content">Sign in</Link>}
      </div>
    );
  const admin = me.role === "admin" || me.role === "super_admin";
  const tabs = TABS.filter((t) => t !== "Membership types" || admin);
  return (
    <>
      <div className="tabs">
        {tabs.map((t) => (
          <button key={t} type="button" className={"chip" + (t === tab ? " on" : "")} onClick={() => setTab(t)}>
            {t}
          </button>
        ))}
      </div>
      {tab === "Membership types" && admin && <TypesTab />}
      {tab === "Events" && <EventsTab />}
      {tab === "News and notices" && <PostsTab />}
      {tab === "Publications" && <PubsTab />}
      {tab === "Gallery" && <GalleryTab />}
      {tab === "Partners" && <PartnersTab />}
    </>
  );
}
