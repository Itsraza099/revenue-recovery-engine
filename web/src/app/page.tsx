"use client";

import type { Session } from "@supabase/supabase-js";
import { useEffect, useState } from "react";

import { Dashboard } from "@/components/Dashboard";
import { Login } from "@/components/Login";
import { configured, supabase } from "@/lib/supabase";

export default function Home() {
  const [session, setSession] = useState<Session | null | undefined>(undefined);

  useEffect(() => {
    supabase.auth.getSession().then(({ data }) => setSession(data.session));
    const { data } = supabase.auth.onAuthStateChange((_event, s) => setSession(s));
    return () => data.subscription.unsubscribe();
  }, []);

  if (!configured) {
    return (
      <main className="m-auto max-w-md p-8 text-sm text-muted">
        Set <code>NEXT_PUBLIC_SUPABASE_URL</code> and{" "}
        <code>NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY</code> (see web/.env.example).
      </main>
    );
  }
  if (session === undefined) return null; // checking for an existing sign-in
  return session ? <Dashboard session={session} /> : <Login />;
}
