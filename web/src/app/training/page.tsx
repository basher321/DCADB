import type { Metadata } from "next";
import { PageHead } from "@/components/sections";
import { ToastButton } from "@/components/toast";

export const metadata: Metadata = { title: "Training" };

const COURSES = [
  ["Project management essentials", "12 CPD points", "6 weeks"],
  ["Ethics and professional conduct", "4 CPD points", "1 day"],
  ["Data skills for professionals", "10 CPD points", "4 weeks"],
];

export default function Training() {
  return (
    <>
      <PageHead title="Training" sub="Courses, CPD points and certifications." />
      <div className="grid g3">
        {COURSES.map(([name, cpd, len]) => (
          <div className="card" key={name}>
            <span className="tag">{cpd}</span>
            <h3 style={{ margin: "12px 0 4px" }}>{name}</h3>
            <p className="mute">{len}</p>
            <ToastButton msg={`Enrolled in ${name}`} style={{ marginTop: 12 }}>
              Enrol
            </ToastButton>
          </div>
        ))}
      </div>
    </>
  );
}
