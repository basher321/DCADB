"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { toast } from "@/components/toast";
import { API_URL, api, can, getMe, type Me } from "@/lib/api";

type Person = {
  id: string;
  full_name: string;
  position: string;
  serial_no: number;
  designation: string | null;
  bio: string | null;
  status: string;
  photo_url: string | null;
};
type Committee = { id: string; name: string; kind: "central" | "sub" | "divisional"; division: string | null; is_active: boolean; members?: Person[] | null };

/** The positions, in the order the website shows them. */
const POSITIONS: [string, string][] = [
  ["founder_president", "Founder & President"],
  ["sr_vice_president", "Sr. Vice President"],
  ["vice_president", "Vice President"],
  ["vice_president_general_secretary", "Vice President & General Secretary"],
  ["director", "Director"],
  ["head_regulatory_compliance", "Head of Regulatory and Compliance"],
  ["adviser", "Advisor"],
  ["general_secretary", "General Secretary"],
  ["joint_secretary", "Joint Secretary"],
  ["treasurer", "Treasurer"],
  ["executive_member", "Executive Member"],
  ["founding_member", "Founding Members"],
  ["digital_marketing", "Digital Marketing"],
  ["lifetime_general_member", "Lifetime General Member"],
];
/** Names for positions saved earlier that are not offered for new people. */
const OTHER: Record<string, string> = { convener: "Convener", member: "Member" };
const LABEL = { ...Object.fromEntries(POSITIONS), ...OTHER } as Record<string, string>;
const RANK = Object.fromEntries([...POSITIONS, ["convener"], ["member"]].map(([k], i) => [k, i])) as Record<string, number>;
const KINDS = { central: "Executive (central) committee", sub: "Sub committee", divisional: "Divisional committee" } as const;
const DIVISIONS = ["dhaka", "chattogram", "rajshahi", "khulna", "barishal", "sylhet", "rangpur", "mymensingh"];
const full = (u: string | null) => (!u ? "" : u.startsWith("/") ? `${API_URL}${u}` : u);
const today = () => new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Dhaka" });

/** Photo picker with a square preview: the website crops photos to the centre square (800 × 800). */
function PhotoPick({ file, current, onPick }: { file: File | null; current?: string | null; onPick: (f: File | null) => void }) {
  const preview = useMemo(() => (file ? URL.createObjectURL(file) : ""), [file]);
  useEffect(() => () => (preview ? URL.revokeObjectURL(preview) : undefined), [preview]);
  const src = preview || full(current ?? null);
  return (
    <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
      <div style={{ width: 84, height: 84, borderRadius: 16, overflow: "hidden", background: "var(--o2)", flex: "none", display: "grid", placeItems: "center" }}>
        {src ? <img src={src} alt="Photo preview" style={{ width: "100%", height: "100%", objectFit: "cover" }} /> : <span className="mute" style={{ fontSize: 12 }}>No photo</span>}
      </div>
      <div>
        <label className="btn ghost" style={{ margin: 0, padding: "8px 14px", fontSize: 14 }}>
          {src ? "Change photo" : "Choose photo"}
          <input
            type="file"
            accept="image/png,image/jpeg,image/webp"
            hidden
            onChange={(e) => {
              const f = e.target.files?.[0] || null;
              e.target.value = "";
              if (f && f.size > 2 * 1024 * 1024) return toast("The photo is larger than 2 MB");
              onPick(f);
            }}
          />
        </label>
        <p className="mute" style={{ fontSize: 12, margin: "6px 0 0" }}>JPG, PNG or WebP up to 2 MB. Square photos fit best; others are cropped to the centre.</p>
      </div>
    </div>
  );
}

async function uploadPhoto(id: string, f: File) {
  const fd = new FormData();
  fd.append("file", f);
  await api(`/v1/admin/committee-members/${id}/photo`, { method: "POST", body: fd });
}

type Draft = { serial_no: string; full_name: string; position: string; designation: string; bio: string };
const blank: Draft = { serial_no: "", full_name: "", position: "founder_president", designation: "", bio: "" };
const toBody = (d: Draft) => ({
  serial_no: d.serial_no === "" ? 0 : Number(d.serial_no),
  full_name: d.full_name.trim(),
  position: d.position,
  designation: d.designation.trim() || null,
  bio: d.bio.trim() || null,
});

/** The same form adds a person or edits one. */
function PersonForm({ start, current, submitLabel, onSave, onCancel }: { start: Draft; current?: string | null; submitLabel: string; onSave: (d: Draft, photo: File | null) => Promise<void>; onCancel?: () => void }) {
  const [d, setD] = useState<Draft>(start);
  const [photo, setPhoto] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof Draft) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setD({ ...d, [k]: e.target.value });
  return (
    <form
      onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        try {
          await onSave(d, photo);
          setD(start);
          setPhoto(null);
        } finally {
          setBusy(false);
        }
      }}
    >
      <div className="grid g3">
        <label>
          <span className="mute" style={{ fontSize: 13 }}>Serial no.</span>
          <input className="field" type="number" min={0} max={10000} placeholder="1" value={d.serial_no} onChange={set("serial_no")} />
        </label>
        <label>
          <span className="mute" style={{ fontSize: 13 }}>Name</span>
          <input className="field" required minLength={2} maxLength={120} value={d.full_name} onChange={set("full_name")} />
        </label>
        <label>
          <span className="mute" style={{ fontSize: 13 }}>Position</span>
          <select className="field" value={d.position} onChange={set("position")}>
            {POSITIONS.map(([k, l]) => (
              <option key={k} value={k}>
                {l}
              </option>
            ))}
            {OTHER[start.position] && <option value={start.position}>{OTHER[start.position]}</option>}
          </select>
        </label>
      </div>
      <label>
        <span className="mute" style={{ fontSize: 13 }}>Designation (optional), e.g. CEO, Example Data Center Ltd. Press Enter for a new line.</span>
        <textarea className="field" rows={2} maxLength={160} value={d.designation} onChange={set("designation")} />
      </label>
      <label>
        <span className="mute" style={{ fontSize: 13 }}>Description (shown in View Profile)</span>
        <textarea className="field" rows={3} maxLength={2000} value={d.bio} onChange={set("bio")} />
      </label>
      <PhotoPick file={photo} current={current} onPick={setPhoto} />
      <p style={{ display: "flex", gap: 8, marginTop: 12 }}>
        <button className="btn" disabled={busy}>
          {busy ? "Saving…" : submitLabel}
        </button>
        {onCancel && (
          <button type="button" className="btn ghost" onClick={onCancel}>
            Cancel
          </button>
        )}
      </p>
    </form>
  );
}

function NewCommittee({ hasCentral, onDone }: { hasCentral: boolean; onDone: (id: string) => void }) {
  const [name, setName] = useState(hasCentral ? "" : "Executive Committee");
  const [kind, setKind] = useState<Committee["kind"]>(hasCentral ? "sub" : "central");
  const [division, setDivision] = useState("dhaka");
  const [busy, setBusy] = useState(false);
  return (
    <form
      className="card"
      style={{ marginBottom: 16 }}
      onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        try {
          const c = await api<Committee>("/v1/admin/committees", { method: "POST", json: { name: name.trim(), kind, division: kind === "divisional" ? division : null } });
          toast(`${c.name} created`);
          setName("");
          onDone(c.id);
        } catch (err) {
          toast(err instanceof Error ? err.message : "Could not create the committee");
        } finally {
          setBusy(false);
        }
      }}
    >
      <h3>New committee</h3>
      <div className="grid g3">
        <input className="field" placeholder="Committee name" required minLength={3} maxLength={160} value={name} onChange={(e) => setName(e.target.value)} />
        <select className="field" value={kind} onChange={(e) => setKind(e.target.value as Committee["kind"])} aria-label="Committee type">
          {(Object.keys(KINDS) as Committee["kind"][]).map((k) => (
            <option key={k} value={k} disabled={k === "central" && hasCentral}>
              {KINDS[k]}
            </option>
          ))}
        </select>
        {kind === "divisional" && (
          <select className="field" value={division} onChange={(e) => setDivision(e.target.value)} aria-label="Division">
            {DIVISIONS.map((d) => (
              <option key={d} value={d}>
                {d[0].toUpperCase() + d.slice(1)}
              </option>
            ))}
          </select>
        )}
      </div>
      <button className="btn" disabled={busy}>
        {busy ? "Creating…" : "Create committee"}
      </button>
    </form>
  );
}

/** BE-13: positions whose empty card (placeholder image, position name) the Leadership page shows when nobody
 *  in the executive (central) committee holds them. */
function EmptyCards() {
  const [picked, setPicked] = useState<string[] | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api<{ positions: string[] }>("/v1/admin/leadership/placeholder-positions")
      .then((r) => setPicked(r.positions))
      .catch((err) => toast(err instanceof Error ? err.message : "Could not load the empty position cards"));
  }, []);
  if (!picked) return null;
  const toggle = (k: string) => setPicked((p) => (p || []).includes(k) ? (p || []).filter((x) => x !== k) : [...(p || []), k]);
  return (
    <form
      className="card"
      style={{ marginTop: 16 }}
      onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        try {
          const order = POSITIONS.map(([k]) => k).filter((k) => picked.includes(k));
          const r = await api<{ positions: string[] }>("/v1/admin/leadership/placeholder-positions", { method: "PUT", json: { positions: order } });
          setPicked(r.positions);
          toast("Empty position cards saved");
        } catch (err) {
          toast(err instanceof Error ? err.message : "Could not save");
        } finally {
          setBusy(false);
        }
      }}
    >
      <h3>Empty position cards on the Leadership page</h3>
      <p className="mute" style={{ fontSize: 13 }}>
        For each position ticked here, the Leadership page shows a card with a placeholder image and the position name while nobody in the executive committee holds it.
      </p>
      <div className="grid g3">
        {POSITIONS.map(([k, label]) => (
          <label key={k} style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <input type="checkbox" checked={picked.includes(k)} onChange={() => toggle(k)} />
            {label}
          </label>
        ))}
      </div>
      <button className="btn" disabled={busy}>
        {busy ? "Saving…" : "Save"}
      </button>
    </form>
  );
}

export function CommitteesForm() {
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const [list, setList] = useState<Committee[] | null>(null);
  const [sel, setSel] = useState("");
  const [cur, setCur] = useState<Committee | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const refresh = () => setVersion((v) => v + 1);

  useEffect(() => {
    getMe().then(setMe).catch(() => setMe(null));
  }, []);

  const loadList = useCallback((pick?: string) => {
    api<Committee[]>("/v1/admin/committees?status=active")
      .then((rows) => {
        setList(rows);
        setSel((s) => pick || s || rows.find((c) => c.kind === "central")?.id || rows[0]?.id || "");
      })
      .catch((err) => {
        toast(err instanceof Error ? err.message : "Could not load committees");
        setList([]);
      });
  }, []);

  useEffect(() => {
    if (can(me, "committees")) loadList();
  }, [me, loadList]);
  useEffect(() => {
    if (!sel) return;
    let live = true;
    api<Committee>(`/v1/admin/committees/${sel}`)
      .then((c) => live && setCur(c))
      .catch((err) => toast(err instanceof Error ? err.message : "Could not load the committee"));
    return () => {
      live = false;
    };
  }, [sel, version]);

  if (me === undefined) return <div className="card">Loading…</div>;
  if (!me || !can(me, "committees"))
    return (
      <div className="card">
        {me ? "You do not have access to committees." : "Please sign in with a staff account."}{" "}
        {!me && <Link href="/staff?next=/admin/committees">Sign in</Link>}
      </div>
    );

  const shown = sel ? cur : null;
  const people = (shown?.members || [])
    .filter((p) => p.status === "active")
    .sort((a, b) => (RANK[a.position] ?? 99) - (RANK[b.position] ?? 99) || a.serial_no - b.serial_no || a.full_name.localeCompare(b.full_name));

  const add = async (d: Draft, photo: File | null) => {
    if (!cur) return;
    try {
      const p = await api<Person>(`/v1/admin/committees/${cur.id}/members`, { method: "POST", json: toBody(d) });
      if (photo) await uploadPhoto(p.id, photo);
      toast(`${p.full_name} added`);
      refresh();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not add the person");
      throw err;
    }
  };
  const save = (p: Person) => async (d: Draft, photo: File | null) => {
    try {
      await api(`/v1/admin/committee-members/${p.id}`, { method: "PATCH", json: toBody(d) });
      if (photo) await uploadPhoto(p.id, photo);
      toast(`${d.full_name} saved`);
      setEditing(null);
      refresh();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not save");
      throw err;
    }
  };
  const removeCommittee = async () => {
    const c = list?.find((x) => x.id === sel);
    if (!c) return;
    if (!window.confirm(`Remove ${c.name}? It and its people are taken off the website. The record is kept in the history.`)) return;
    try {
      await api(`/v1/admin/committees/${c.id}/dissolve`, { method: "POST", json: { dissolved_on: today() } });
      toast(`${c.name} removed`);
      setSel("");
      loadList();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not remove the committee");
    }
  };
  const remove = async (p: Person) => {
    if (!window.confirm(`Remove ${p.full_name} from ${cur?.name}? They are kept as a former member and no longer shown on the website.`)) return;
    try {
      await api(`/v1/admin/committee-members/${p.id}/end`, { method: "POST", json: { ended_on: today() } });
      toast(`${p.full_name} removed`);
      refresh();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not remove");
    }
  };

  return (
    <>
      <NewCommittee key={list?.some((c) => c.kind === "central") ? "c" : "n"} hasCentral={!!list?.some((c) => c.kind === "central")} onDone={(id) => loadList(id)} />

      {list && list.length > 0 && (
        <div className="card" style={{ marginBottom: 16 }}>
          <label>
            <span className="mute" style={{ fontSize: 13 }}>Committee</span>
            <select className="field" value={sel} onChange={(e) => setSel(e.target.value)}>
              {list.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name} ({KINDS[c.kind]})
                </option>
              ))}
            </select>
          </label>
          {sel && (
            <button type="button" className="mini no" onClick={removeCommittee}>
              Remove this committee
            </button>
          )}
        </div>
      )}

      {shown && cur && (
        <>
          <div className="card" style={{ marginBottom: 16 }}>
            <h3>Add a person to {cur.name}</h3>
            <PersonForm start={blank} submitLabel="Add person" onSave={add} />
          </div>
          <div className="card">
            <h3>
              {cur.name}: {people.length} {people.length === 1 ? "person" : "people"}
            </h3>
            {!people.length && <p className="mute">Nobody yet. Add the first person above.</p>}
            {people.map((p) =>
              editing === p.id ? (
                <div key={p.id} className="card sm" style={{ margin: "10px 0" }}>
                  <PersonForm
                    start={{ serial_no: String(p.serial_no), full_name: p.full_name, position: p.position, designation: p.designation || "", bio: p.bio || "" }}
                    current={p.photo_url}
                    submitLabel="Save changes"
                    onSave={save(p)}
                    onCancel={() => setEditing(null)}
                  />
                </div>
              ) : (
                <div key={p.id} style={{ display: "flex", gap: 12, alignItems: "center", padding: "10px 0", borderBottom: "1px solid var(--line)" }}>
                  <div style={{ width: 56, height: 56, borderRadius: 12, overflow: "hidden", background: "var(--o2)", flex: "none" }}>
                    {p.photo_url && <img src={full(p.photo_url)} alt={p.full_name} style={{ width: "100%", height: "100%", objectFit: "cover" }} />}
                  </div>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <b>
                      {p.serial_no}. {p.full_name}
                    </b>
                    <div className="mute" style={{ fontSize: 13 }}>
                      {LABEL[p.position] || p.position}
                      {p.designation ? ` · ${p.designation}` : ""}
                    </div>
                  </div>
                  <button type="button" className="btn ghost" style={{ padding: "8px 14px", fontSize: 14 }} onClick={() => setEditing(p.id)}>
                    Edit
                  </button>
                  <button type="button" className="btn ghost" style={{ padding: "8px 14px", fontSize: 14 }} onClick={() => remove(p)}>
                    Remove
                  </button>
                </div>
              ),
            )}
          </div>
        </>
      )}

      <EmptyCards />
    </>
  );
}
