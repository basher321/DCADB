"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { toast } from "@/components/toast";
import { api, getMe, type Me } from "@/lib/api";

type Role = Me["role"];
type User = { id: string; email: string; full_name: string; role: Role; status: Me["status"]; last_login_at: string | null };

const ROLE_LABEL: Record<Role, string> = {
  member: "Member",
  content_editor: "Content editor",
  finance: "Finance",
  admin: "Admin",
  super_admin: "Super admin",
};
const HIGH: Role[] = ["admin", "super_admin"];
const STATUS_LABEL: Record<Me["status"], string> = {
  pending_verification: "Not confirmed yet",
  active: "Active",
  suspended: "Suspended",
  archived: "Archived",
};

/** Roles this person may give: only a super admin gives or takes admin and super admin. */
const allowedRoles = (me: Me): Role[] =>
  (Object.keys(ROLE_LABEL) as Role[]).filter((r) => me.role === "super_admin" || !HIGH.includes(r));

function Invite({ me, onDone }: { me: Me; onDone: () => void }) {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<Role>("content_editor");
  const [busy, setBusy] = useState(false);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await api("/v1/admin/staff/invite", { method: "POST", json: { full_name: name, email, role } });
      toast(`Invitation sent to ${email}`);
      setName("");
      setEmail("");
      onDone();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not send the invitation");
    } finally {
      setBusy(false);
    }
  };
  return (
    <form className="card" onSubmit={submit} style={{ marginBottom: 16 }}>
      <h3>Invite a staff member</h3>
      <p className="mute" style={{ fontSize: 14 }}>
        They get an email with a link to choose their own password. The link works once, for 72 hours.
      </p>
      <div className="grid g3">
        <input className="field" placeholder="Full name" value={name} onChange={(e) => setName(e.target.value)} required />
        <input className="field" type="email" placeholder="Email address" value={email} onChange={(e) => setEmail(e.target.value)} required />
        <select className="field" value={role} onChange={(e) => setRole(e.target.value as Role)} aria-label="Role">
          {allowedRoles(me)
            .filter((r) => r !== "member")
            .map((r) => (
              <option key={r} value={r}>
                {ROLE_LABEL[r]}
              </option>
            ))}
        </select>
      </div>
      <button className="btn" disabled={busy}>
        {busy ? "Sending…" : "Send invitation"}
      </button>
    </form>
  );
}

function RolePicker({ me, u, onChanged }: { me: Me; u: User; onChanged: (u: User) => void }) {
  const [busy, setBusy] = useState(false);
  const canEdit = u.id !== me.id && (me.role === "super_admin" || !HIGH.includes(u.role));
  if (!canEdit) return <span className="tag">{ROLE_LABEL[u.role]}</span>;
  const change = async (role: Role) => {
    if (role === u.role) return;
    if (HIGH.includes(role) && !window.confirm(`Make ${u.full_name} ${ROLE_LABEL[role].toLowerCase()}? They will be able to manage the whole website.`)) return;
    setBusy(true);
    try {
      const r = await api<User>(`/v1/admin/users/${u.id}/role`, { method: "PATCH", json: { role } });
      onChanged(r);
      toast(`${u.full_name} is now ${ROLE_LABEL[r.role].toLowerCase()}`);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not change the role");
    } finally {
      setBusy(false);
    }
  };
  return (
    <select className="field" style={{ margin: 0, padding: "8px 10px" }} value={u.role} disabled={busy} onChange={(e) => change(e.target.value as Role)} aria-label={`Role of ${u.full_name}`}>
      {allowedRoles(me).map((r) => (
        <option key={r} value={r}>
          {ROLE_LABEL[r]}
        </option>
      ))}
    </select>
  );
}

export function UsersForm() {
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const [q, setQ] = useState("");
  const [rows, setRows] = useState<User[] | null>(null);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const LIMIT = 25;

  useEffect(() => {
    getMe().then(setMe).catch(() => setMe(null));
  }, []);

  const load = useCallback(async () => {
    try {
      const r = await api<{ items: User[]; total: number }>(`/v1/admin/users?limit=${LIMIT}&page=${page}${q ? `&q=${encodeURIComponent(q)}` : ""}`);
      setRows(r.items);
      setTotal(r.total);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not load the list");
      setRows([]);
    }
  }, [q, page]);

  useEffect(() => {
    if (me && HIGH.includes(me.role)) {
      const t = setTimeout(load, 250);
      return () => clearTimeout(t);
    }
  }, [me, load]);

  if (me === undefined) return <div className="card">Loading…</div>;
  if (!me || !HIGH.includes(me.role))
    return (
      <div className="card">
        {me ? "This page is for admins and super admins." : "Please sign in with a staff account."}{" "}
        {!me && <Link href="/staff?next=/admin/users">Sign in</Link>}
      </div>
    );

  const pages = Math.max(1, Math.ceil(total / LIMIT));
  return (
    <>
      <Invite me={me} onDone={load} />
      <div className="card">
        <h3>Everyone with an account</h3>
        <input
          className="field"
          placeholder="Search by name or email"
          value={q}
          onChange={(e) => {
            setQ(e.target.value);
            setPage(1);
          }}
        />
        <div style={{ overflowX: "auto" }}>
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Email</th>
                <th>Status</th>
                <th style={{ minWidth: 170 }}>Role</th>
              </tr>
            </thead>
            <tbody>
              {rows === null ? (
                <tr>
                  <td colSpan={4}>Loading…</td>
                </tr>
              ) : rows.length === 0 ? (
                <tr>
                  <td colSpan={4} className="mute">
                    Nobody found.
                  </td>
                </tr>
              ) : (
                rows.map((u) => (
                  <tr key={u.id}>
                    <td>
                      {u.full_name}
                      {u.id === me.id && <span className="mute"> (you)</span>}
                    </td>
                    <td>{u.email}</td>
                    <td>
                      <span className={u.status === "active" ? "tag" : "tag w"}>{STATUS_LABEL[u.status]}</span>
                    </td>
                    <td>
                      <RolePicker me={me} u={u} onChanged={(n) => setRows((rs) => rs && rs.map((x) => (x.id === n.id ? { ...x, ...n } : x)))} />
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
        {pages > 1 && (
          <p style={{ display: "flex", gap: 8, alignItems: "center", marginTop: 12 }}>
            <button className="btn ghost" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
              Previous
            </button>
            <span className="mute">
              Page {page} of {pages}
            </span>
            <button className="btn ghost" disabled={page >= pages} onClick={() => setPage((p) => p + 1)}>
              Next
            </button>
          </p>
        )}
      </div>
    </>
  );
}
