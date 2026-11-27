"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

type Row = { id: string; full_name: string; profession: string | null; organization: string | null; city: string | null; category_name: string };

export function DirectorySearch() {
  const [q, setQ] = useState("");
  const [rows, setRows] = useState<Row[] | null>(null);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState("");

  useEffect(() => {
    const t = setTimeout(() => {
      const qs = new URLSearchParams({ limit: "50" });
      if (q.trim().length >= 2) qs.set("q", q.trim());
      api<{ items: Row[]; total: number }>(`/v1/directory?${qs}`)
        .then((r) => {
          setRows(r.items);
          setTotal(r.total);
          setError("");
        })
        .catch((e) => setError(e.message));
    }, 300);
    return () => clearTimeout(t);
  }, [q]);

  return (
    <>
      <input className="field" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search members" aria-label="Search members" style={{ maxWidth: 420 }} />
      <div className="card" style={{ marginTop: 12 }}>
        {error && <p className="err">{error}</p>}
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Profession</th>
              <th>City</th>
              <th>Category</th>
            </tr>
          </thead>
          <tbody>
            {rows === null ? (
              <tr>
                <td colSpan={4} className="mute">
                  Loading…
                </td>
              </tr>
            ) : rows.length ? (
              rows.map((p) => (
                <tr key={p.id}>
                  <td>{p.full_name}</td>
                  <td>{[p.profession, p.organization].filter(Boolean).join(", ")}</td>
                  <td>{p.city}</td>
                  <td>{p.category_name}</td>
                </tr>
              ))
            ) : (
              <tr>
                <td colSpan={4} className="mute">
                  {q ? "No members match. Try a city or profession." : "Approved members who choose to be listed will appear here."}
                </td>
              </tr>
            )}
          </tbody>
        </table>
        {rows && total > rows.length && (
          <p className="mute" style={{ marginTop: 8 }}>
            Showing {rows.length} of {total}. Search to narrow the list.
          </p>
        )}
      </div>
    </>
  );
}
