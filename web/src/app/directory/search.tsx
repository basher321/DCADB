"use client";

import { useState } from "react";
import { useDemo } from "@/lib/demo-store";

export function DirectorySearch() {
  const { people } = useDemo();
  const [q, setQ] = useState("");
  const rows = people.filter((p) => [p.name, p.profession, p.city].join(" ").toLowerCase().includes(q.toLowerCase()));
  return (
    <>
      <input className="field" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search members" aria-label="Search members" style={{ maxWidth: 420 }} />
      <div className="card" style={{ marginTop: 12 }}>
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Profession</th>
              <th>City</th>
            </tr>
          </thead>
          <tbody>
            {rows.length ? (
              rows.map((p, i) => (
                <tr key={p.name + i}>
                  <td>{p.name}</td>
                  <td>{p.profession}</td>
                  <td>{p.city}</td>
                </tr>
              ))
            ) : (
              <tr>
                <td colSpan={3} className="mute">
                  No members match. Try a city or profession.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </>
  );
}
