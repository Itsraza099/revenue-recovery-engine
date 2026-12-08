# Going live: Supabase + Vercel

Steps marked **👤 You** need your accounts or a browser sign-in. Everything else can be run
for you once those are done. Never paste keys or passwords into a chat: put them in `.env`
(ignored by git) or the service's own settings page.

## 1. Create the Supabase project

1. **👤 You:** in the Supabase dashboard, create a project (name: `revenue-recovery-engine`,
   region: London / eu-west-2). Save the database password in your password manager.
2. **👤 You:** in a terminal, sign the CLI in (opens your browser):

   ```bash
   supabase login
   ```

3. Link the repo to the project and apply the migration:

   ```bash
   supabase link --project-ref YOUR-PROJECT-REF     # asks for the database password
   supabase db push                                  # applies supabase/migrations
   ```

## 2. Lock down sign-in

**👤 You**, in the Supabase dashboard:

- **Authentication > Sign In / Providers > Email:** turn off *Allow new users to sign up*
  (reviewers are invited, not self-registered) and turn on *Secure password change*.
- **Authentication > Users > Add user:** create the demo reviewer, e.g.
  `demo@<your-domain>` with a throwaway password, and tick *Auto confirm*.

## 3. Load the demo data

Put the project's connection string in `.env` as `DATABASE_URL` (**👤 You:** Supabase >
Connect > Session pooler; it contains the database password). Then:

```bash
uv run --env-file .env python scripts/add_reviewer.py demo@<your-domain>
uv run --env-file .env python scripts/seed_demo.py --reset
```

`seed_demo.py --reset` also puts the demo back to its starting state after visitors have
approved everything.

## 4. Deploy the dashboard on Vercel

1. **👤 You:** in Vercel, *Add New > Project*, import `revenue-recovery-engine` from
   GitHub and set **Root Directory** to `web`.
2. **👤 You:** add the environment variables from [web/.env.example](../web/.env.example):
   the project URL and publishable key (Supabase > Settings > API Keys), plus the demo
   email and password if the login page should offer *Try the demo*.
3. Deploy. Copy the URL into Supabase > Authentication > URL Configuration > Site URL.

## 5. Real Claude drafts (optional, any time)

**👤 You:** create an API key in the Anthropic Console and put it in `.env` as
`ANTHROPIC_API_KEY`, with `DRAFTER=claude`. Re-run `seed_demo.py --reset` and the cases
get drafts written by Claude instead of the template.

## What's public, and why that's fine

- The publishable key and project URL ship to every visitor's browser. They only let a
  visitor act as whoever they signed in as; row-level security decides the rest.
- The demo reviewer's password is public on purpose. That account can see and decide the
  simulated cases, and nothing else: it can't change amounts or recipients, add reviewers,
  or read the event queue. *Secure password change* stops visitors changing its password.
- The database password, service-role key and Anthropic key are never in the browser or in
  git.
