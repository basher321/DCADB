"use client";

import { useEffect, useState } from "react";
import { api, queryParam } from "@/lib/api";

function Status({ error, ok }: { error?: string; ok?: string }) {
  if (error) return <p role="alert" style={{ color: "#b42318", margin: "10px 0 0" }}>{error}</p>;
  if (ok) return <p role="status" style={{ color: "var(--g)", margin: "10px 0 0" }}>{ok}</p>;
  return null;
}

function useForm() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [ok, setOk] = useState("");
  const run = async (fn: () => Promise<string | void>) => {
    setBusy(true);
    setError("");
    setOk("");
    try {
      const msg = await fn();
      if (msg) setOk(msg);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  };
  return { busy, error, ok, run };
}

export function LoginForm() {
  const f = useForm();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  return (
    <form
      className="card"
      style={{ maxWidth: 440 }}
      onSubmit={(e) => {
        e.preventDefault();
        f.run(async () => {
          const r = await api<{ user: { role: string } }>("/v1/auth/login", { method: "POST", json: { email, password } });
          const next = queryParam("next");
          window.location.href = next.startsWith("/") && !next.startsWith("//") ? next : r.user.role === "member" ? "/member" : "/admin";
        });
      }}
    >
      <input className="field" type="email" autoComplete="email" placeholder="Email address" aria-label="Email address" required value={email} onChange={(e) => setEmail(e.target.value)} />
      <input className="field" type="password" autoComplete="current-password" placeholder="Password" aria-label="Password" required value={password} onChange={(e) => setPassword(e.target.value)} />
      <button type="submit" className="btn g" disabled={f.busy}>{f.busy ? "Signing in…" : "Sign in"}</button>
      <Status error={f.error} />
      <p className="mute" style={{ marginTop: 14 }}>
        <a href="/forgot-password">Forgot your password?</a> · <a href="/register">Create an account</a>
      </p>
    </form>
  );
}

/** Staff page: user name (email) and password only. While the website has no super admin yet, the same
 *  two fields create the first super admin (POST /v1/auth/setup), who then signs in straight away. */
export function StaffForm() {
  const f = useForm();
  const [setup, setSetup] = useState<boolean | null>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  useEffect(() => {
    api<{ needed: boolean }>("/v1/auth/setup").then((r) => setSetup(r.needed)).catch(() => setSetup(false));
  }, []);
  if (setup === null) return <div className="card" style={{ maxWidth: 440 }}>Loading…</div>;
  return (
    <form
      className="card"
      style={{ maxWidth: 440 }}
      onSubmit={(e) => {
        e.preventDefault();
        f.run(async () => {
          if (setup) {
            await api("/v1/auth/setup", { method: "POST", json: { email, password } });
            const to = "/admin/settings"; // full page load, so the header shows the new session
            window.location.href = to;
            return;
          }
          const r = await api<{ user: { role: string } }>("/v1/auth/login", { method: "POST", json: { email, password } });
          if (r.user.role === "member") {
            await api("/v1/auth/logout", { method: "POST" }).catch(() => null);
            throw new Error("This page is for DCAB staff. Members sign in on the member login page.");
          }
          const next = queryParam("next");
          window.location.href = next.startsWith("/") && !next.startsWith("//") ? next : "/admin";
        });
      }}
    >
      {setup && (
        <p style={{ marginTop: 0 }}>
          <b>Set up the website.</b> No super admin exists yet: choose the user name and password of the super admin. Use your email
          address as the user name; it is also used if you forget your password.
        </p>
      )}
      <input className="field" type="email" autoComplete="username" placeholder="User name (your email address)" aria-label="User name" required value={email} onChange={(e) => setEmail(e.target.value)} />
      <input
        className="field"
        type="password"
        autoComplete={setup ? "new-password" : "current-password"}
        placeholder={setup ? "Password (at least 10 characters)" : "Password"}
        aria-label="Password"
        required
        minLength={setup ? 10 : undefined}
        value={password}
        onChange={(e) => setPassword(e.target.value)}
      />
      <button type="submit" className="btn g" disabled={f.busy}>
        {f.busy ? "Please wait…" : setup ? "Create super admin and sign in" : "Sign in"}
      </button>
      <Status error={f.error} />
      {!setup && (
        <p className="mute" style={{ marginTop: 14 }}>
          <a href="/forgot-password">Forgot your password?</a>
        </p>
      )}
    </form>
  );
}

export function RegisterForm() {
  const f = useForm();
  const [v, setV] = useState({ full_name: "", email: "", phone: "", password: "" });
  const set = (k: keyof typeof v) => (e: React.ChangeEvent<HTMLInputElement>) => setV({ ...v, [k]: e.target.value });
  return (
    <form
      className="card"
      style={{ maxWidth: 440 }}
      onSubmit={(e) => {
        e.preventDefault();
        f.run(async () => {
          const r = await api<{ message: string }>("/v1/auth/register", { method: "POST", json: { ...v, phone: v.phone || null } });
          return r.message + " Open the link in the email to finish.";
        });
      }}
    >
      <input className="field" placeholder="Full name" aria-label="Full name" autoComplete="name" required minLength={2} value={v.full_name} onChange={set("full_name")} />
      <input className="field" type="email" placeholder="Email address" aria-label="Email address" autoComplete="email" required value={v.email} onChange={set("email")} />
      <input className="field" type="tel" placeholder="Mobile number (optional), e.g. 01712345678" aria-label="Mobile number" autoComplete="tel" value={v.phone} onChange={set("phone")} />
      <input className="field" type="password" placeholder="Password (at least 10 characters)" aria-label="Password" autoComplete="new-password" required minLength={10} value={v.password} onChange={set("password")} />
      <button type="submit" className="btn g" disabled={f.busy || !!f.ok}>{f.busy ? "Creating…" : "Create account"}</button>
      <Status error={f.error} ok={f.ok} />
      <p className="mute" style={{ marginTop: 14 }}>
        Already have an account? <a href="/login">Sign in</a>
      </p>
    </form>
  );
}

export function ForgotForm() {
  const f = useForm();
  const [email, setEmail] = useState("");
  return (
    <form
      className="card"
      style={{ maxWidth: 440 }}
      onSubmit={(e) => {
        e.preventDefault();
        f.run(async () => (await api<{ message: string }>("/v1/auth/password/forgot", { method: "POST", json: { email } })).message);
      }}
    >
      <input className="field" type="email" placeholder="Email address" aria-label="Email address" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
      <button type="submit" className="btn g" disabled={f.busy || !!f.ok}>Send reset link</button>
      <Status error={f.error} ok={f.ok} />
    </form>
  );
}

export function ResetForm() {
  const f = useForm();
  const [password, setPassword] = useState("");
  const [again, setAgain] = useState("");
  const [done, setDone] = useState(false);
  return (
    <form
      className="card"
      style={{ maxWidth: 440 }}
      onSubmit={(e) => {
        e.preventDefault();
        f.run(async () => {
          if (password !== again) throw new Error("The two passwords are not the same.");
          await api("/v1/auth/password/reset", { method: "POST", json: { token: queryParam("token"), new_password: password } });
          setDone(true);
          return "Your password is set. You can sign in now.";
        });
      }}
    >
      <input className="field" type="password" placeholder="New password (at least 10 characters)" aria-label="New password" autoComplete="new-password" required minLength={10} value={password} onChange={(e) => setPassword(e.target.value)} />
      <input className="field" type="password" placeholder="Type it again" aria-label="Repeat new password" autoComplete="new-password" required minLength={10} value={again} onChange={(e) => setAgain(e.target.value)} />
      {done ? <a className="btn g" href="/login">Sign in</a> : <button type="submit" className="btn g" disabled={f.busy}>Save password</button>}
      <Status error={f.error} ok={f.ok} />
    </form>
  );
}

export function VerifyEmail() {
  const [state, setState] = useState<"working" | "ok" | "bad">("working");
  const [msg, setMsg] = useState("");
  useEffect(() => {
    const token = queryParam("token");
    if (!token) {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- the page was opened without the emailed link
      setState("bad");
      setMsg("Open this page from the link in your confirmation email.");
      return;
    }
    api("/v1/auth/verify-email", { method: "POST", json: { token } })
      .then(() => setState("ok"))
      .catch((e) => {
        setState("bad");
        setMsg(e.message);
      });
  }, []);
  return (
    <div className="card" style={{ maxWidth: 440 }}>
      {state === "working" && <p>Confirming your email…</p>}
      {state === "ok" && (
        <>
          <p>Your email is confirmed. You can sign in now.</p>
          <a className="btn g" href="/login">Sign in</a>
        </>
      )}
      {state === "bad" && <Status error={msg || "This link is invalid or has expired."} />}
    </div>
  );
}
