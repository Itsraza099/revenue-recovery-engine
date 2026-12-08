"use client";

import type { Session } from "@supabase/supabase-js";
import { useEffect, useMemo, useState } from "react";

import { CaseDetail } from "@/components/CaseDetail";
import { supabase } from "@/lib/supabase";
import {
  ago,
  type CaseStatus,
  money,
  REASON_LABEL,
  type RecoveryCase,
  STATUS_LABEL,
} from "@/lib/types";

type Filter = "pending_review" | "decided" | "recovered" | "all";

const FILTERS: { id: Filter; label: string; matches: (s: CaseStatus) => boolean }[] = [
  { id: "pending_review", label: "Needs review", matches: (s) => s === "pending_review" },
  {
    id: "decided",
    label: "Decided",
    matches: (s) => s === "approved" || s === "rejected" || s === "sent",
  },
  { id: "recovered", label: "Recovered", matches: (s) => s === "recovered" },
  { id: "all", label: "All", matches: () => true },
];

const URGENCY_STYLE = {
  high: "bg-red-50 text-red-700 ring-red-200 dark:bg-red-950 dark:text-red-300 dark:ring-red-900",
  medium:
    "bg-amber-50 text-amber-800 ring-amber-200 dark:bg-amber-950 dark:text-amber-300 dark:ring-amber-900",
  low: "bg-slate-50 text-slate-700 ring-slate-200 dark:bg-slate-900 dark:text-slate-300 dark:ring-slate-700",
};

export function Dashboard({ session }: { session: Session }) {
  const [cases, setCases] = useState<RecoveryCase[]>([]);
  const [fresh, setFresh] = useState<Set<number>>(new Set());
  const [isReviewer, setIsReviewer] = useState<boolean | null>(null);
  const [filter, setFilter] = useState<Filter>("pending_review");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [live, setLive] = useState(false);

  useEffect(() => {
    Promise.all([
      supabase.from("recovery_cases").select("*").order("created_at", { ascending: false }),
      supabase.from("reviewers").select("user_id").eq("user_id", session.user.id),
    ]).then(([{ data: rows }, { data: me }]) => {
      setCases((rows ?? []) as RecoveryCase[]);
      setIsReviewer((me ?? []).length > 0);
    });
    // Live updates. Realtime applies the same row-level security, so a user only ever
    // receives changes to rows they're allowed to read.
    const channel = supabase
      .channel("recovery_cases")
      .on(
        "postgres_changes",
        { event: "*", schema: "public", table: "recovery_cases" },
        (change) => {
          if (change.eventType === "INSERT") {
            const row = change.new as RecoveryCase;
            setCases((prev) => [row, ...prev.filter((c) => c.id !== row.id)]);
            setFresh((prev) => new Set(prev).add(row.id));
          } else if (change.eventType === "UPDATE") {
            const row = change.new as RecoveryCase;
            setCases((prev) => prev.map((c) => (c.id === row.id ? row : c)));
          } else if (change.eventType === "DELETE") {
            const id = (change.old as { id: number }).id;
            setCases((prev) => prev.filter((c) => c.id !== id));
          }
        },
      )
      .subscribe((status) => setLive(status === "SUBSCRIBED"));
    return () => {
      supabase.removeChannel(channel);
    };
  }, [session.user.id]);

  const visible = useMemo(() => {
    const match = FILTERS.find((f) => f.id === filter)!.matches;
    return cases.filter((c) => match(c.status));
  }, [cases, filter]);

  const selected = cases.find((c) => c.id === selectedId) ?? visible[0] ?? null;

  const totals = useMemo(() => {
    const sum = (s: (c: RecoveryCase) => boolean) =>
      cases.filter(s).reduce((t, c) => t + c.amount_pence, 0);
    return {
      atRisk: sum((c) => c.status === "pending_review" || c.status === "approved"),
      recovered: sum((c) => c.status === "recovered"),
      pending: cases.filter((c) => c.status === "pending_review").length,
      decided: cases.filter((c) => ["approved", "rejected", "sent"].includes(c.status)).length,
    };
  }, [cases]);

  return (
    <div className="mx-auto w-full max-w-6xl px-4 py-6 sm:px-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Recovery Review</h1>
          <p className="text-sm text-muted">
            Failed payments with an AI-drafted email, waiting for a person to decide.
          </p>
        </div>
        <div className="flex items-center gap-3 text-sm">
          <span className="flex items-center gap-1.5 text-muted" title="Realtime connection">
            <span
              className={`h-2 w-2 rounded-full ${live ? "bg-emerald-500" : "bg-slate-400"}`}
            />
            {live ? "Live" : "Connecting"}
          </span>
          <span className="hidden text-muted sm:inline">{session.user.email}</span>
          <button
            onClick={() => supabase.auth.signOut()}
            className="rounded-md border border-border bg-surface px-3 py-1.5 hover:bg-background"
          >
            Sign out
          </button>
        </div>
      </header>

      {isReviewer === false && (
        <div className="mt-6 rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-950 dark:text-amber-200">
          You&apos;re signed in, but you aren&apos;t a reviewer, so the database&apos;s
          row-level security shows you no cases at all. That&apos;s the point: the rule lives
          in Postgres, not in this page.
        </div>
      )}

      <section className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Stat label="Needs review" value={String(totals.pending)} />
        <Stat label="At risk" value={money(totals.atRisk)} hint="pending and approved" />
        <Stat label="Recovered" value={money(totals.recovered)} hint="customer paid" />
        <Stat label="Decided" value={String(totals.decided)} />
      </section>

      <nav className="mt-6 flex gap-1 overflow-x-auto" aria-label="Filter cases">
        {FILTERS.map((f) => {
          const n = cases.filter((c) => f.matches(c.status)).length;
          return (
            <button
              key={f.id}
              onClick={() => {
                setFilter(f.id);
                setSelectedId(null);
              }}
              aria-pressed={filter === f.id}
              className={`whitespace-nowrap rounded-md px-3 py-1.5 text-sm ${
                filter === f.id
                  ? "bg-surface font-medium shadow-sm ring-1 ring-border"
                  : "text-muted hover:text-foreground"
              }`}
            >
              {f.label} <span className="text-muted">{n}</span>
            </button>
          );
        })}
      </nav>

      <div className="mt-3 grid gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <ul className="divide-y divide-border overflow-hidden rounded-lg border border-border bg-surface">
          {visible.length === 0 && (
            <li className="p-6 text-center text-sm text-muted">Nothing here right now.</li>
          )}
          {visible.map((c) => (
            <li key={c.id}>
              <button
                onClick={() => setSelectedId(c.id)}
                aria-current={selected?.id === c.id}
                className={`block w-full px-4 py-3 text-left hover:bg-background ${
                  fresh.has(c.id) ? "arrive" : ""
                } ${selected?.id === c.id ? "bg-background" : ""}`}
              >
                <div className="flex items-baseline justify-between gap-3">
                  <span className="truncate font-medium">
                    {c.customer_name ?? c.customer_email}
                  </span>
                  <span className="font-mono text-sm tabular-nums">
                    {money(c.amount_pence, c.currency)}
                  </span>
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-muted">
                  <span
                    className={`rounded px-1.5 py-0.5 ring-1 ${URGENCY_STYLE[c.draft.urgency]}`}
                  >
                    {c.draft.urgency}
                  </span>
                  <span>{REASON_LABEL[c.draft.failure_reason] ?? c.draft.failure_reason}</span>
                  <span aria-hidden>·</span>
                  <span>{filter === "all" ? STATUS_LABEL[c.status] : ago(c.created_at)}</span>
                </div>
              </button>
            </li>
          ))}
        </ul>

        {selected ? (
          <CaseDetail key={selected.id} item={selected} userId={session.user.id} />
        ) : (
          <div className="hidden rounded-lg border border-dashed border-border p-8 text-center text-sm text-muted lg:block">
            Select a case to review its draft.
          </div>
        )}
      </div>
    </div>
  );
}

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-lg border border-border bg-surface p-4">
      <div className="text-xs text-muted">{label}</div>
      <div className="mt-1 text-xl font-semibold tabular-nums">{value}</div>
      {hint && <div className="text-xs text-muted">{hint}</div>}
    </div>
  );
}
