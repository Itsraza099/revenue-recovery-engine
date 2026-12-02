-- Core tables for the recovery pipeline.

-- Every Stripe event, stored once. The unique constraint is the idempotency guarantee, and the
-- table doubles as the work queue: the worker claims due rows with FOR UPDATE SKIP LOCKED.
create table public.webhook_events (
    id               bigint generated always as identity primary key,
    stripe_event_id  text        not null unique,
    event_type       text        not null,
    payload          jsonb       not null,
    received_at      timestamptz not null default now(),
    next_attempt_at  timestamptz not null default now(),
    attempts         int         not null default 0,
    last_error       text,
    processed_at     timestamptz,
    dead_lettered_at timestamptz
);

create index webhook_events_due on public.webhook_events (next_attempt_at)
    where processed_at is null and dead_lettered_at is null;

-- Events that failed after every retry. A person investigates and replays them.
create table public.dead_letter_events (
    id               bigint generated always as identity primary key,
    webhook_event_id bigint      not null unique references public.webhook_events (id),
    failed_at        timestamptz not null default now(),
    attempts         int         not null,
    error            text        not null
);

-- One case per failed invoice, holding the LLM draft until a reviewer decides.
create table public.recovery_cases (
    id                 bigint generated always as identity primary key,
    stripe_invoice_id  text        not null unique,
    stripe_customer_id text,
    customer_name      text,
    customer_email     text        not null,
    amount_pence       int         not null check (amount_pence > 0),
    currency           text        not null default 'gbp',
    payment_attempt    int,
    failure_detail     text,
    draft              jsonb       not null,
    -- What the reviewer actually approved (they may edit the draft).
    final_subject      text,
    final_body         text,
    status             text        not null default 'pending_review'
        check (status in ('pending_review', 'approved', 'rejected', 'sent', 'recovered')),
    reviewed_by        uuid references auth.users (id),
    reviewed_at        timestamptz,
    sent_at            timestamptz,
    recovered_at       timestamptz,
    created_at         timestamptz not null default now()
);

-- Who may review cases.
create table public.reviewers (
    user_id uuid primary key references auth.users (id)
);

-- Row-level security: with RLS on and no policy, nobody but the service role sees anything.
alter table public.webhook_events     enable row level security;
alter table public.dead_letter_events enable row level security;
alter table public.recovery_cases     enable row level security;
alter table public.reviewers          enable row level security;

create policy "reviewers read cases" on public.recovery_cases
    for select to authenticated
    using (exists (select 1 from public.reviewers r where r.user_id = auth.uid()));

create policy "reviewers decide pending cases" on public.recovery_cases
    for update to authenticated
    using (
        status = 'pending_review'
        and exists (select 1 from public.reviewers r where r.user_id = auth.uid())
    )
    with check (status in ('approved', 'rejected') and reviewed_by = auth.uid());

create policy "reviewers see themselves" on public.reviewers
    for select to authenticated
    using (user_id = auth.uid());

-- RLS decides which rows; column privileges decide which fields. A reviewer can record a
-- decision and edit the wording, but never the amount, the customer's email or the draft.
revoke insert, update, delete, truncate on public.recovery_cases from anon, authenticated;
grant update (status, reviewed_by, reviewed_at, final_subject, final_body)
    on public.recovery_cases to authenticated;
revoke all on public.webhook_events, public.dead_letter_events from anon, authenticated;
revoke insert, update, delete, truncate on public.reviewers from anon, authenticated;

-- Push case changes to the approval dashboard in real time.
alter publication supabase_realtime add table public.recovery_cases;
