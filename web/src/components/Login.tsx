"use client";

import { type FormEvent, useState } from "react";

import { supabase } from "@/lib/supabase";

const DEMO_EMAIL = process.env.NEXT_PUBLIC_DEMO_EMAIL;
const DEMO_PASSWORD = process.env.NEXT_PUBLIC_DEMO_PASSWORD;

export function Login() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function signIn(e: FormEvent | null, creds?: { email: string; password: string }) {
    e?.preventDefault();
    setBusy(true);
    setError(null);
    const { error } = await supabase.auth.signInWithPassword(creds ?? { email, password });
    if (error) setError(error.message);
    setBusy(false);
  }

  return (
    <main className="m-auto w-full max-w-sm px-4 py-16">
      <h1 className="text-2xl font-semibold tracking-tight">Recovery Review</h1>
      <p className="mt-2 text-sm text-muted">
        Failed payments arrive here with an AI-drafted email. Nothing is sent until a reviewer
        approves it.
      </p>

      <form onSubmit={signIn} className="mt-8 space-y-3">
        <label className="block text-sm">
          Email
          <input
            type="email"
            required
            autoComplete="username"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="mt-1 w-full rounded-md border border-border bg-surface px-3 py-2"
          />
        </label>
        <label className="block text-sm">
          Password
          <input
            type="password"
            required
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="mt-1 w-full rounded-md border border-border bg-surface px-3 py-2"
          />
        </label>
        {error && (
          <p role="alert" className="text-sm text-red-600 dark:text-red-400">
            {error}
          </p>
        )}
        <button
          type="submit"
          disabled={busy}
          className="w-full rounded-md bg-accent px-3 py-2 text-sm font-medium text-white disabled:opacity-60"
        >
          Sign in
        </button>
      </form>

      {DEMO_EMAIL && DEMO_PASSWORD && (
        <div className="mt-8 rounded-lg border border-border bg-surface p-4 text-sm">
          <p className="font-medium">Just looking?</p>
          <p className="mt-1 text-muted">
            Sign in as the demo reviewer. All customers and payments are simulated.
          </p>
          <button
            type="button"
            disabled={busy}
            onClick={() => signIn(null, { email: DEMO_EMAIL, password: DEMO_PASSWORD })}
            className="mt-3 rounded-md border border-border px-3 py-1.5 font-medium hover:bg-background"
          >
            Try the demo
          </button>
        </div>
      )}
    </main>
  );
}
