"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { can, getMe, queryParam, type Me, type Permission } from "@/lib/api";
import { EventsTab } from "./events-tab";
import { GalleryTab } from "./gallery-tab";
import { OrgsTab } from "./orgs-tab";
import { PagesTab } from "./pages-tab";
import { PartnersTab } from "./partners-tab";
import { PostsTab } from "./posts-tab";
import { PubsTab } from "./pubs-tab";
import { TypesTab } from "./types-tab";

const TABS = ["Membership types", "Events", "News and notices", "Pages", "Publications", "Gallery", "Partners", "Partner organizations"] as const;
type Tab = (typeof TABS)[number];
const SLUG: Record<Tab, string> = { "Membership types": "types", Events: "events", "News and notices": "news", Publications: "publications", Gallery: "gallery", Partners: "partners", Pages: "pages", "Partner organizations": "organizations" };
// BE-18: each tab needs its permission area
const NEED: Record<Tab, Permission> = {
  "Membership types": "categories",
  Events: "events",
  "News and notices": "content",
  Publications: "content",
  Gallery: "content",
  Partners: "content",
  Pages: "content",
  "Partner organizations": "content",
};
const tabsFor = (me: Me | null) => TABS.filter((t) => can(me, NEED[t]));

export function ContentForm() {
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const [tab, setTab] = useState<Tab>("Events");
  useEffect(() => {
    getMe()
      .then((m) => {
        setMe(m);
        const mine = tabsFor(m);
        const want = mine.find((t) => SLUG[t] === queryParam("tab"));
        if (want) setTab(want);
        else if (mine.length) setTab(mine[0]);
      })
      .catch(() => setMe(null));
  }, []);

  if (me === undefined) return <div className="card">Loading…</div>;
  const tabs = tabsFor(me);
  if (!me || !tabs.length)
    return (
      <div className="card">
        {me ? "You do not have access to website content." : "Please sign in with a staff account."}{" "}
        {!me && <Link href="/staff?next=/admin/content">Sign in</Link>}
      </div>
    );
  return (
    <>
      <div className="tabs">
        {tabs.map((t) => (
          <button key={t} type="button" className={"chip" + (t === tab ? " on" : "")} onClick={() => setTab(t)}>
            {t}
          </button>
        ))}
      </div>
      {tabs.includes(tab) && (
        <>
          {tab === "Membership types" && <TypesTab />}
          {tab === "Events" && <EventsTab />}
          {tab === "News and notices" && <PostsTab />}
          {tab === "Publications" && <PubsTab />}
          {tab === "Gallery" && <GalleryTab />}
          {tab === "Partners" && <PartnersTab />}
          {tab === "Pages" && <PagesTab />}
          {tab === "Partner organizations" && <OrgsTab />}
        </>
      )}
    </>
  );
}
