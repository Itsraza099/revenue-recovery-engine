# Revenue Recovery Engine

**Win back failed subscription payments automatically, without ever sending a bad email.**
Stripe webhooks are verified and processed exactly once, Claude drafts a recovery email as
validated JSON, and a person approves it before it goes out.

[![CI](https://github.com/Itsraza099/revenue-recovery-engine/actions/workflows/ci.yml/badge.svg)](https://github.com/Itsraza099/revenue-recovery-engine/actions/workflows/ci.yml)
![Stripe](https://img.shields.io/badge/Stripe-webhooks-635BFF)
![Supabase](https://img.shields.io/badge/Supabase-RLS%20%2B%20realtime-3ECF8E)
![Claude](https://img.shields.io/badge/Claude-structured%20outputs-D97757)

| | |
|---|---|
| **Problem** | Failed card payments silently churn customers; generic dunning emails get ignored. |
| **Solution** | React to each failure in real time with a tailored email, keeping a person in control of what's sent. |
| **Shows** | Event-driven architecture, webhook security, idempotency, retries with backoff, dead-letter queues, structured LLM output, human-in-the-loop, row-level security |
| **Stack** | Python · FastAPI · Postgres / Supabase (Auth, RLS, Realtime) · Claude API · Next.js · Stripe · n8n |

## Architecture

```mermaid
flowchart LR
    S[Stripe] -->|signed webhook| R[FastAPI receiver<br/>verify, store once, 200]
    R -->|insert, ignore duplicates| E[(webhook_events<br/>= the queue)]
    E -->|SKIP LOCKED| W[Python worker<br/>retries 1, 5, 25 min]
    W -->|structured output| L[Claude]
    W --> C[(recovery_cases)]
    W -->|gave up| DLQ[(dead_letter_events)]
    C -->|realtime| UI[Approval dashboard]
    UI -->|approve| N[n8n: send email]
```

## What happens to a batch of real-world events

Real output from the local demo ([scripts/simulate.py](scripts/simulate.py) sends correctly
signed Stripe events; CI runs the same thing on every push):

```text
Failed payments:
  Acme Analytics Ltd (£49.00)                  -> 200 accepted
  Bluebell Bakery (£19.00)                     -> 200 accepted
  ...
The awkward cases:
  Same event delivered again                   -> 200 duplicate
  Forged signature                             -> 400 signature does not match
  Genuine signature, but 10 minutes old        -> 400 timestamp outside tolerance (possible replay)
  Card retried and failed again (attempt 2)    -> 200 accepted
  Bluebell's retry succeeded (invoice.paid)    -> 200 accepted

Worker:
  invoice.payment_failed: case opened (insufficient_funds, medium)
  invoice.payment_failed: case opened (card_expired, medium)
  ...
  invoice.payment_failed: case already open (pending_review)    <- one case per invoice
  invoice.paid: case recovered                                   <- no email needed
```

## Engineering highlights

- **Only Stripe can trigger it.** Every request's HMAC signature is checked in constant time,
  and requests older than five minutes are refused, so a captured request can't be replayed.
  ([signature.py](src/recovery/signature.py))
- **Each event is handled once, even when Stripe sends it twice.** Stripe's event id is an
  idempotency key enforced by a unique constraint, not a check-then-insert race.
  ([store.py](src/recovery/store.py))
- **The receiver is fast and dumb; the worker is careful.** The receiver only verifies,
  stores and returns 200. The worker claims events with `FOR UPDATE SKIP LOCKED` (several
  can run side by side) and handles each in a savepoint, so a failure leaves no half-written
  case. ([worker.py](src/recovery/worker.py))
- **Nothing is lost when a step fails.** Retries back off after 1, 5 and 25 minutes, then
  the event moves to a dead-letter table with its error. Malformed events go there at once.
- **The LLM can't go off-script.** Claude's reply is constrained to a JSON schema
  (structured outputs), then validated again: known failure reasons only, length limits,
  no extra fields, and **no URLs**: the model writes `{{update_link}}` and the real Stripe
  payment page is filled in at send time, so a link can't be hallucinated.
  ([schemas.py](src/recovery/schemas.py), [drafting.py](src/recovery/drafting.py))
- **Customer-typed text is treated as data.** Names go to the model inside a fenced block
  the system prompt says never to obey; the tests use a name that tries to grant a discount.
- **Reviewers see and change only what they're allowed to.** Row-level security decides
  which cases a reviewer can see and decide; column privileges stop them changing the
  amount, the recipient or the draft, even with direct database access.
  ([migration](supabase/migrations/20261125000000_init.sql))
- Design decisions: [0001](docs/decisions/0001-receiver-in-code-workflow-in-n8n.md) (receiver
  in code), [0002](docs/decisions/0002-worker-in-python-n8n-for-delivery.md) (why processing
  moved from n8n to a tested Python worker).

## Proving it's safe

Database tests run against real Postgres in CI, with the Supabase roles (`anon`,
`authenticated`) and `auth.uid()` reproduced by [local_stub.sql](supabase/local_stub.sql).

| Break it on purpose | What catches it | Status |
|---|---|---|
| Send the same event twice | Second returns `duplicate`, stored once | ✅ tested |
| Change one byte of the body, or forge the signature | `400`, nothing stored | ✅ tested |
| Replay a signed request after 5 minutes | Rejected as a replay | ✅ tested |
| Stripe sends four failures for one invoice | One case, not four | ✅ tested |
| LLM invents a failure reason, a URL, or forgets the link | Validation rejects it; retried | ✅ tested |
| LLM refuses or is cut off | Treated as a failed attempt; retried | ✅ tested |
| Drafting fails four times | Event lands in `dead_letter_events` | ✅ tested |
| A draft fails halfway through | No partial case left behind | ✅ tested |
| Two workers run at once | Never take the same event (`SKIP LOCKED`) | ✅ tested |
| Customer pays before anyone reviews | Case closes as `recovered`, no email | ✅ tested |
| Non-reviewer or anonymous user reads cases | Sees nothing (RLS) | ✅ tested |
| Reviewer edits the amount or recipient | Permission denied (column privileges) | ✅ tested |
| Reviewer approves as someone else, or marks a case `sent` | Rejected by the policy | ✅ tested |

## Build progress

- [x] Webhook receiver: signatures, replay protection, idempotent Postgres storage
- [x] Worker: case creation, retries with backoff, dead letters, recovered-payment closing
- [x] Claude drafting with structured outputs and a no-key template drafter
- [x] Database schema with RLS, column privileges and realtime, tested in CI
- [x] Simulator and end-to-end rehearsal in CI
- [ ] Real Claude drafts and real Stripe test-mode events (needs API keys)
- [x] Approval dashboard: Next.js, Supabase Auth and Realtime ([web/](web/))
- [ ] Live on Supabase + Vercel ([deploy guide](docs/deploy.md))
- [ ] n8n: send approved emails, alert on dead letters
- [ ] Demo recording

## How I worked

Each choice has a [decision record](docs/decisions/). See all projects on
[my profile](https://github.com/Itsraza099).

<details>
<summary><b>Run locally</b></summary>

Needs [uv](https://docs.astral.sh/uv/) and Docker. No accounts needed: the simulator signs
events like Stripe, and `DRAFTER=template` drafts without an API key.

```bash
cp .env.example .env
make install db initdb
make serve            # receiver on :8000 (leave running)
make simulate         # in another terminal: send signed events
make worker           # process them (Ctrl-C to stop)
make check            # lint, types, tests
```

With real services: set `DRAFTER=claude` and `ANTHROPIC_API_KEY`, and forward Stripe
test-mode events with `stripe listen --forward-to localhost:8000/webhooks/stripe`.
</details>
