-- Just enough of Supabase for the migration to run on plain Postgres (tests, CI, local demo).
-- Real Supabase provides all of this; never run this file against a Supabase project.
--
--   auth.users / auth.uid()  -> who is signed in (Supabase reads it from the JWT)
--   anon / authenticated     -> the roles API requests run as
--   service_role             -> the backend's role, which bypasses RLS
--   supabase_realtime        -> the publication the dashboard subscribes to

do $$
begin
    if not exists (select from pg_roles where rolname = 'anon') then
        create role anon nologin noinherit;
    end if;
    if not exists (select from pg_roles where rolname = 'authenticated') then
        create role authenticated nologin noinherit;
    end if;
    if not exists (select from pg_roles where rolname = 'service_role') then
        create role service_role nologin noinherit bypassrls;
    end if;
end
$$;

create schema if not exists auth;
create table if not exists auth.users (id uuid primary key, email text);

-- Supabase's auth.uid(): the signed-in user's id from the request's JWT claims.
create or replace function auth.uid() returns uuid
language sql stable as $$
    select nullif(current_setting('request.jwt.claims', true)::jsonb ->> 'sub', '')::uuid
$$;

grant usage on schema auth to anon, authenticated, service_role;
grant execute on function auth.uid() to anon, authenticated, service_role;
grant usage on schema public to anon, authenticated, service_role;

-- Supabase's defaults: API roles get table privileges, and RLS does the real gatekeeping.
alter default privileges in schema public grant all on tables to anon, authenticated, service_role;
alter default privileges in schema public grant all on sequences to anon, authenticated, service_role;

do $$
begin
    if not exists (select from pg_publication where pubname = 'supabase_realtime') then
        create publication supabase_realtime;
    end if;
end
$$;
