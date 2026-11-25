# Revenue Recovery Engine

**Win back failed subscription payments automatically, without ever sending a bad email.**
Stripe webhooks are verified and processed exactly once, an LLM drafts a recovery email as
validated JSON, and a person approves it in a live dashboard before it goes out.

[![CI](https://github.com/Itsraza099/revenue-recovery-engine/actions/workflows/ci.yml/badge.svg)](https://github.com/Itsraza099/revenue-recovery-engine/actions/workflows/ci.yml)
![Stripe](https://img.shields.io/badge/Stripe-webhooks-635BFF)
![Supabase](https://img.shields.io/badge/Supabase-RLS%20%2B%20realtime-3ECF8E)
![n8n](https://img.shields.io/badge/n8n-workflows-EA4B71)

<!-- Add here once built: short screen recording of a case appearing live and being approved. -->

| | |
|---|---|
| **Problem** | Failed card payments silently churn customers; generic dunning emails get ignored. |
| **Solution** | React to each failure in real time with a tailored email, keeping a person in control of what's sent. |
| **Shows** | Event-driven architecture, webhook security, idempotency, retries with backoff, dead-letter queues, structured LLM output, human-in-the-loop, row-level security |
| **Stack** | Python · FastAPI · Stripe · Supabase (Postgres, Auth, Realtime) · n8n · Claude · Next.js |

## Architecture

```mermaid
flowchart LR
    S[Stripe] -->|signed webhook| R[FastAPI receiver<br/>verify signature]
    R -->|insert, ignore duplicates| E[(webhook_events)]
    E --> N[n8n workflow<br/>retries + backoff]
    N -->|JSON schema| L[Claude]
    N --> C[(recovery_cases)]
    N -->|gave up| DLQ[(dead_letter_events)]
    C -->|realtime| UI[Approval dashboard]
    UI -->|approve| N
    N --> M[Email customer]
```

## Engineering highlights

- **Only Stripe can trigger it.** Every request's HMAC signature is checked in constant time,
  and requests older than five minutes are refused, so a captured request can't be replayed.
  ([signature.py](src/recovery/signature.py))
- **Each event is handled once, even when Stripe sends it twice.** Stripe's event id is an
  idempotency key enforced by a unique constraint. ([store.py](src/recovery/store.py))
- **The LLM can't go off-script.** Its reply must match a strict schema (known failure reasons,
  length limits, no extra fields); anything else is rejected and retried, never shown.
  ([schemas.py](src/recovery/schemas.py))
- **Nothing is lost when a step fails** *(in progress)*. Retries back off (1, 5, 25 minutes),
  then the event moves to a dead-letter table for a person to investigate.
- **Reviewers see only what they're allowed to.** Row-level security policies live in the
  [database migration](supabase/migrations/20261125000000_init.sql).
- Why the receiver is code and the workflow is n8n:
  [decision 0001](docs/decisions/0001-receiver-in-code-workflow-in-n8n.md).

## Proving it's safe

| Break it on purpose | What catches it | Status |
|---|---|---|
| Send the same event twice | Second returns `duplicate`, stored once | ✅ tested |
| Change one byte of the body | `400`, nothing stored | ✅ tested |
| Replay a signed request after 5 minutes | Rejected as a replay | ✅ tested |
| LLM invents a failure reason | Schema validation rejects it | ✅ tested |
| LLM call fails three times | Event lands in `dead_letter_events` | planned |
| Non-reviewer signs in | Dashboard shows nothing (RLS) | planned |

## Build progress

- [x] Webhook receiver with signature verification and idempotent storage
- [x] LLM output schema
- [x] Database schema with RLS and realtime
- [ ] n8n workflow with retries and dead-letter handling
- [ ] Approval dashboard (Next.js + Supabase realtime)
- [ ] Demo recording

## How I worked

Each choice has a [decision record](docs/decisions/); the [glossary](docs/glossary.md) is my
own explanation of each concept. See all projects on [my profile](https://github.com/Itsraza099).

<details>
<summary><b>Run locally</b></summary>

Needs [uv](https://docs.astral.sh/uv/) and the [Stripe CLI](https://docs.stripe.com/stripe-cli) (test mode).

```bash
cp .env.example .env
make install
make serve                                          # receiver on :8000
stripe listen --forward-to localhost:8000/webhooks/stripe
stripe trigger invoice.payment_failed
make check
```
</details>
