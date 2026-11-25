-- Core tables for the recovery pipeline.

-- Every Stripe event, stored once. The unique constraint is the idempotency guarantee.
create table public.webhook_events (
    id              bigint generated always as identity primary key,
    stripe_event_id text        not null unique,
    event_type      text        not null,
    payload         jsonb       not null,
    received_at     timestamptz not null default now(),
    processed_at    timestamptz,
    attempts        int         not null default 0,
    last_error      text
);

-- Events that failed after all retries. A person investigates and replays them.
create table public.dead_letter_events (
    id              bigint generated always as identity primary key,
    webhook_event_id bigint     not null references public.webhook_events (id),
    failed_at       timestamptz not null default now(),
    error           text        not null
);

-- One case per failed invoice, holding the LLM draft until a reviewer decides.
create table public.recovery_cases (
    id              bigint generated always as identity primary key,
    stripe_invoice_id text      not null unique,
    customer_email  text        not null,
    amount_pence    int         not null,
    draft           jsonb,
    status          text        not null default 'pending_review'
        check (status in ('pending_review', 'approved', 'rejected', 'sent', 'recovered')),
    reviewed_by     uuid references auth.users (id),
    reviewed_at     timestamptz,
    created_at      timestamptz not null default now()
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

-- Push case changes to the approval dashboard in real time.
alter publication supabase_realtime add table public.recovery_cases;
