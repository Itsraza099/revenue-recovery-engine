# Revenue Recovery Engine

[![CI](https://github.com/Itsraza099/revenue-recovery-engine/actions/workflows/ci.yml/badge.svg)](https://github.com/Itsraza099/revenue-recovery-engine/actions/workflows/ci.yml)

Event-driven automation that recovers failed SaaS payments. Stripe webhooks are verified
and stored exactly once, an LLM drafts a recovery email as validated JSON, and a person
approves it in a live dashboard before anything is sent.

> **Status:** scaffolded. Signature verification, duplicate-safe event storage, the LLM
> output schema and the database schema with RLS exist; the n8n workflow and dashboard are next.

## Architecture

```mermaid
flowchart LR
    S[Stripe<br/>test mode] -->|signed webhook| R[FastAPI receiver<br/>verify signature]
    R -->|insert, ignore duplicates| E[(webhook_events)]
    E --> N[n8n workflow<br/>retries + backoff]
    N -->|JSON schema| L[Claude]
    N --> C[(recovery_cases)]
    N -->|gave up| DLQ[(dead_letter_events)]
    C -->|realtime| UI[Approval dashboard]
    UI -->|approve| N
    N --> M[Email customer]
```

## Run locally

```bash
cp .env.example .env
make install
make serve                                          # receiver on :8000
stripe listen --forward-to localhost:8000/webhooks/stripe
stripe trigger invoice.payment_failed
```

## Break it on purpose

- [x] Send the same event twice → second one returns `duplicate`, stored once (`tests/test_webhook.py`)
- [x] Change one byte of the body → `400`, nothing stored (`tests/test_signature.py`)
- [x] Replay a signed request after 5 minutes → rejected
- [x] LLM returns a made-up `failure_reason` → validation error (`tests/test_schemas.py`)
- [ ] Make the LLM call fail three times → event lands in `dead_letter_events`
- [ ] Sign in as a non-reviewer → dashboard shows no cases (RLS)

## Learning notes

- [Decision records](docs/decisions/) · [Glossary](docs/glossary.md) · [Interview check](docs/interview-check.md)
