import { createBrowserClient } from "@supabase/ssr";

// The publishable key is meant to be public: it only lets the browser act as the signed-in
// user, and the database's row-level security decides what that user can see and change.
// The service-role key never comes near this app.
const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
const key = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;

export const configured = Boolean(url && key);

export const supabase = createBrowserClient(
  url ?? "http://localhost:54321",
  key ?? "missing-key",
);
