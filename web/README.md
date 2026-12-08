# Approval dashboard

Next.js app where reviewers sign in (Supabase Auth), watch failed-payment cases arrive live
(Supabase Realtime), edit the AI draft, and approve or reject it.

The page holds no secrets and makes no security decisions. It talks to Supabase with the
public publishable key, and every rule (who can see cases, who can decide them, which
fields they can change) is enforced by row-level security and column privileges in
[the migration](../supabase/migrations/20261125000000_init.sql), tested in CI.

```bash
cp .env.example .env.local   # fill in your Supabase URL and publishable key
npm install
npm run dev
```
