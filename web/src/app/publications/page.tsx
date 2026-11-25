import type { Metadata } from "next";
import { PageHead } from "@/components/sections";
import { ToastButton } from "@/components/toast";

export const metadata: Metadata = { title: "Publications" };

const PUBS = [
  ["Journal", "Vol. 24, Issue 2"],
  ["Magazine", "DCAB Monthly, November"],
  ["Report", "Annual report 2025"],
];

export default function Publications() {
  return (
    <>
      <PageHead title="Publications" sub="Journals, magazines and annual reports." />
      <div className="grid g3">
        {PUBS.map(([kind, title]) => (
          <div className="card" key={title}>
            <span className="tag w">{kind}</span>
            <h3 style={{ margin: "12px 0" }}>{title}</h3>
            <ToastButton msg="Download started">Download PDF</ToastButton>
          </div>
        ))}
      </div>
    </>
  );
}
