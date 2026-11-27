"use client";

import { useState } from "react";
import { api, getMe } from "@/lib/api";
import { toast } from "./toast";

/** Start an SSLCommerz payment for an invoice and send the browser to the gateway page. */
export async function payInvoice(invoiceId: string) {
  const r = await api<{ gateway_url: string }>(`/v1/payments/invoices/${invoiceId}/sslcommerz`, { method: "POST" });
  window.location.href = r.gateway_url;
}

const toLogin = () => {
  window.location.href = `/login?next=${encodeURIComponent(window.location.pathname)}`;
};

function useBusy() {
  const [busy, setBusy] = useState(false);
  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    try {
      await fn();
    } catch (e) {
      toast(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };
  return { busy, run };
}

export function RegisterButton({ slug, title }: { slug: string; title: string }) {
  const { busy, run } = useBusy();
  return (
    <button
      type="button"
      className="mini"
      style={{ marginTop: 8 }}
      disabled={busy}
      onClick={() =>
        run(async () => {
          if (!(await getMe())) return toLogin();
          const r = await api<{ status: string; invoice_id: string | null }>(`/v1/events/${slug}/register`, {
            method: "POST",
            json: { join_waitlist: false },
          });
          if (r.status === "pending_payment" && r.invoice_id) {
            toast(`Place held for ${title}. Opening payment…`);
            await payInvoice(r.invoice_id);
          } else toast(r.status === "waitlisted" ? `You are on the waitlist for ${title}` : `Registered for ${title}`);
        })
      }
    >
      {busy ? "Please wait…" : "Register"}
    </button>
  );
}

export function EnrolButton({ slug, title }: { slug: string; title: string }) {
  const { busy, run } = useBusy();
  return (
    <button
      type="button"
      className="mini"
      style={{ marginTop: 12 }}
      disabled={busy}
      onClick={() =>
        run(async () => {
          if (!(await getMe())) return toLogin();
          const r = await api<{ status: string; invoice_id: string | null }>(`/v1/training/${slug}/enrol`, { method: "POST" });
          if (r.status === "pending_payment" && r.invoice_id) {
            toast(`Place held for ${title}. Opening payment…`);
            await payInvoice(r.invoice_id);
          } else toast(`Enrolled in ${title}`);
        })
      }
    >
      {busy ? "Please wait…" : "Enrol"}
    </button>
  );
}

export function PayButton({ invoiceId, label = "Pay now", className = "mini ok" }: { invoiceId: string; label?: string; className?: string }) {
  const { busy, run } = useBusy();
  return (
    <button type="button" className={className} disabled={busy} onClick={() => run(() => payInvoice(invoiceId))}>
      {busy ? "Opening…" : label}
    </button>
  );
}
