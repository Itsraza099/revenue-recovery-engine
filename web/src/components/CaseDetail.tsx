"use client";

import { useState } from "react";

import { supabase } from "@/lib/supabase";
import { ago, money, REASON_LABEL, type RecoveryCase, STATUS_LABEL } from "@/lib/types";

const PLACEHOLDER = "{{update_link}}";

export function CaseDetail({ item, userId }: { item: RecoveryCase; userId: string }) {
  const [subject, setSubject] = useState(item.final_subject ?? item.draft.email_subject);
  const [body, setBody] = useState(item.final_body ?? item.draft.email_body);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const pending = item.status === "pending_review";
  const missingLink = !body.includes(PLACEHOLDER);

  async function decide(status: "approved" | "rejected") {
    setBusy(true);
    setError(null);
    // The database decides whether this is allowed: only reviewers, only pending cases,
    // only as yourself, and only these columns. The page can't widen any of that.
    const { error } = await supabase
      .from("recovery_cases")
      .update({
        status,
        reviewed_by: userId,
        reviewed_at: new Date().toISOString(),
        final_subject: status === "approved" ? subject : null,
        final_body: status === "approved" ? body : null,
      })
      .eq("id", item.id);
    if (error) setError(error.message);
    setBusy(false);
  }

  return (
    <article className="rounded-lg border border-border bg-surface p-5">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">{item.customer_name ?? "Unnamed customer"}</h2>
          <p className="text-sm text-muted">{item.customer_email}</p>
        </div>
        <div className="text-right">
          <div className="font-mono text-lg tabular-nums">
            {money(item.amount_pence, item.currency)}
          </div>
          <div className="text-xs text-muted">{STATUS_LABEL[item.status]}</div>
        </div>
      </header>

      <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-2 text-sm sm:grid-cols-4">
        <Fact
          label="Why it failed"
          value={REASON_LABEL[item.draft.failure_reason] ?? item.draft.failure_reason}
        />
        <Fact label="Model confidence" value={`${Math.round(item.draft.confidence * 100)}%`} />
        <Fact label="Payment attempt" value={String(item.payment_attempt ?? "–")} />
        <Fact label="Arrived" value={ago(item.created_at)} />
      </dl>

      <div className="mt-5 space-y-3">
        <label className="block text-sm font-medium">
          Subject
          <input
            value={subject}
            onChange={(e) => setSubject(e.target.value)}
            disabled={!pending}
            className="mt-1 w-full rounded-md border border-border bg-background px-3 py-2 font-normal disabled:opacity-70"
          />
        </label>
        <label className="block text-sm font-medium">
          Email
          <textarea
            value={body}
            onChange={(e) => setBody(e.target.value)}
            disabled={!pending}
            rows={9}
            className="mt-1 w-full resize-y rounded-md border border-border bg-background px-3 py-2 font-normal leading-relaxed disabled:opacity-70"
          />
        </label>
        <p className={`text-xs ${missingLink ? "text-red-600 dark:text-red-400" : "text-muted"}`}>
          {missingLink
            ? `The email needs ${PLACEHOLDER}: that's where the customer's secure Stripe payment link goes.`
            : `${PLACEHOLDER} becomes the customer's Stripe payment page when the email is sent. The AI never writes links.`}
        </p>
      </div>

      {error && (
        <p role="alert" className="mt-3 text-sm text-red-600 dark:text-red-400">
          {error}
        </p>
      )}

      {pending ? (
        <div className="mt-5 flex flex-wrap gap-2">
          <button
            onClick={() => decide("approved")}
            disabled={busy || missingLink}
            className="rounded-md bg-accent px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            Approve email
          </button>
          <button
            onClick={() => decide("rejected")}
            disabled={busy}
            className="rounded-md border border-border px-4 py-2 text-sm font-medium hover:bg-background disabled:opacity-50"
          >
            Reject
          </button>
        </div>
      ) : (
        <p className="mt-5 text-sm text-muted">
          {item.status === "recovered"
            ? "The customer paid, so no email is needed."
            : `${STATUS_LABEL[item.status]}${item.reviewed_at ? ` ${ago(item.reviewed_at)}` : ""}. Decisions are final; the database won't accept a second one.`}
        </p>
      )}
    </article>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="mt-0.5">{value}</dd>
    </div>
  );
}
