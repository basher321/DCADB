import type { Metadata } from "next";
import { EnrolButton } from "@/components/actions";
import { Empty, PageHead } from "@/components/sections";
import { fmtDate, getCourses } from "@/lib/live";

export const metadata: Metadata = { title: "Training" };

export default async function Training() {
  const { items } = await getCourses();
  return (
    <>
      <PageHead title="Training" sub="Courses, CPD points and certifications." />
      {items.length ? (
        <div className="grid g3">
          {items.map((c) => (
            <div className="card" key={c.id}>
              <span className="tag">{c.cpd_points} CPD points</span>
              <h3 style={{ margin: "12px 0 4px" }}>{c.title}</h3>
              <p className="mute">
                {[c.duration_text, c.starts_on && `Starts ${fmtDate(c.starts_on)}`, c.fee_display, c.members_only && "Members only"]
                  .filter(Boolean)
                  .join(" · ")}
              </p>
              {c.status === "published" && <EnrolButton slug={c.slug} title={c.title} />}
            </div>
          ))}
        </div>
      ) : (
        <Empty>New courses will be announced here.</Empty>
      )}
    </>
  );
}
