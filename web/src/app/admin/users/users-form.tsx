"use client";

import Link from "next/link";
import { Fragment, useCallback, useEffect, useState } from "react";
import { toast } from "@/components/toast";
import { api, can, getMe, type Me, type Permission } from "@/lib/api";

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

type PermItem = { key: Permission; label: string; default: boolean; allowed: boolean };
type PermOut = { user_id: string; role: Role; editable: boolean; items: PermItem[] };
const STAFF_ROLES: Role[] = ["content_editor", "finance", "admin"];

/** BE-18: a super admin ticks the areas one staff person may use. Defaults come from the role. */
function PermissionsPanel({ u, onClose }: { u: User; onClose: () => void }) {
  const [data, setData] = useState<PermOut | null>(null);
  const [on, setOn] = useState<Set<Permission>>(new Set());
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api<PermOut>(`/v1/admin/users/${u.id}/permissions`)
      .then((d) => {
        setData(d);
        setOn(new Set(d.items.filter((i) => i.allowed).map((i) => i.key)));
      })
      .catch((err) => {
        toast(err instanceof Error ? err.message : "Could not load the permissions");
        onClose();
      });
  }, [u.id, onClose]);
  if (!data) return <p className="mute">Loading permissions…</p>;
  const toggle = (k: Permission) =>
    setOn((s) => {
      const n = new Set(s);
      if (n.has(k)) n.delete(k);
      else n.add(k);
      return n;
    });
  const save = async (keys: Permission[]) => {
    setBusy(true);
    try {
      const d = await api<PermOut>(`/v1/admin/users/${u.id}/permissions`, { method: "PUT", json: { permissions: keys } });
      setData(d);
      setOn(new Set(d.items.filter((i) => i.allowed).map((i) => i.key)));
      toast(`Permissions saved for ${u.full_name}`);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not save the permissions");
    } finally {
      setBusy(false);
    }
  };
  const defaults = data.items.filter((i) => i.default).map((i) => i.key);
  return (
    <div className="perm">
      <p className="mute" style={{ marginBottom: 10 }}>
        What {u.full_name} ({ROLE_LABEL[data.role].toLowerCase()}) may use. Ticks marked <b>role default</b> come with the role;
        changes count on their next click, no new sign-in. Changing the role resets this list.
      </p>
      <div className="perm-list">
        {data.items.map((i) => (
          <label key={i.key} className={on.has(i.key) !== i.default ? "perm-changed" : undefined}>
            <input type="checkbox" checked={on.has(i.key)} disabled={busy} onChange={() => toggle(i.key)} />
            <span>
              {i.label}
              {i.default && <em> · role default</em>}
            </span>
          </label>
        ))}
      </div>
      <p style={{ display: "flex", flexWrap: "wrap", gap: 8, marginTop: 12 }}>
        <button type="button" className="btn" disabled={busy} onClick={() => save(data.items.filter((i) => on.has(i.key)).map((i) => i.key))}>
          Save permissions
        </button>
        <button type="button" className="btn ghost" disabled={busy} onClick={() => save(defaults)}>
          Reset to role defaults
        </button>
        <button type="button" className="btn ghost" disabled={busy} onClick={onClose}>
          Close
        </button>
      </p>
    </div>
  );
}

export function UsersForm() {
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const [q, setQ] = useState("");
  const [rows, setRows] = useState<User[] | null>(null);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState<string | null>(null);
  const closePanel = useCallback(() => setOpen(null), []);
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
    if (me && can(me, "users")) {
      const t = setTimeout(load, 250);
      return () => clearTimeout(t);
    }
  }, [me, load]);

  if (me === undefined) return <div className="card">Loading…</div>;
  if (!me || !can(me, "users"))
    return (
      <div className="card">
        {me ? "You do not have access to Users and staff." : "Please sign in with a staff account."}{" "}
        {!me && <Link href="/staff?next=/admin/users">Sign in</Link>}
      </div>
    );

  const pages = Math.max(1, Math.ceil(total / LIMIT));
  const superAdmin = me.role === "super_admin";
  const cols = superAdmin ? 5 : 4;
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
                {superAdmin && <th>Permissions</th>}
              </tr>
            </thead>
            <tbody>
              {rows === null ? (
                <tr>
                  <td colSpan={cols}>Loading…</td>
                </tr>
              ) : rows.length === 0 ? (
                <tr>
                  <td colSpan={cols} className="mute">
                    Nobody found.
                  </td>
                </tr>
              ) : (
                rows.map((u) => (
                  <Fragment key={u.id}>
                    <tr>
                      <td>
                        {u.full_name}
                        {u.id === me.id && <span className="mute"> (you)</span>}
                      </td>
                      <td>{u.email}</td>
                      <td>
                        <span className={u.status === "active" ? "tag" : "tag w"}>{STATUS_LABEL[u.status]}</span>
                      </td>
                      <td>
                        <RolePicker
                          me={me}
                          u={u}
                          onChanged={(n) => {
                            setRows((rs) => rs && rs.map((x) => (x.id === n.id ? { ...x, ...n } : x)));
                            if (open === n.id) setOpen(null);
                          }}
                        />
                      </td>
                      {superAdmin && (
                        <td>
                          {STAFF_ROLES.includes(u.role) && u.id !== me.id ? (
                            <button type="button" className="mini" onClick={() => setOpen(open === u.id ? null : u.id)}>
                              {open === u.id ? "Hide" : "Permissions"}
                            </button>
                          ) : (
                            <span className="mute">{u.role === "super_admin" ? "Everything" : "—"}</span>
                          )}
                        </td>
                      )}
                    </tr>
                    {superAdmin && open === u.id && (
                      <tr>
                        <td colSpan={cols}>
                          <PermissionsPanel u={u} onClose={closePanel} />
                        </td>
                      </tr>
                    )}
                  </Fragment>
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
