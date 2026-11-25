import type { Metadata } from "next";
import { PageHead } from "@/components/sections";

export const metadata: Metadata = { title: "Committees" };

const COMMITTEES = [
  ["Executive committee", "Central", "15 members"],
  ["Education sub-committee", "Sub-committee", "9 members"],
  ["Ethics sub-committee", "Sub-committee", "7 members"],
  ["Dhaka division", "Divisional", "22 members"],
  ["Chattogram division", "Divisional", "18 members"],
  ["Sylhet division", "Divisional", "12 members"],
];

export default function Committees() {
  return (
    <>
      <PageHead title="Committees" sub="Central, sub and divisional committees at work." />
      <div className="grid g3">
        {COMMITTEES.map(([name, kind, size]) => (
          <div className="card" key={name}>
            <span className={"tag" + (kind === "Central" ? "" : " w")}>{kind}</span>
            <h3 style={{ marginTop: 12 }}>{name}</h3>
            <p className="mute">{size}</p>
          </div>
        ))}
      </div>
    </>
  );
}
