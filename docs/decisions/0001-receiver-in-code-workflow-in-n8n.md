# 0001. Webhook receiver in code, workflow in n8n

- Status: Accepted, amended by [0002](0002-worker-in-python-n8n-for-delivery.md)
- Date: 2026-11-25

## Context
Failed payments arrive as Stripe webhooks. Each must be verified, stored exactly once,
turned into an LLM-drafted recovery email, approved by a person, then sent.

## Decision
- A small **FastAPI receiver** verifies the signature and stores the event with its Stripe
  id as an idempotency key, then returns 200 fast. Nothing slow happens in the request.
- **n8n** picks up stored events and runs the slower steps (LLM call, case creation,
  sending), with retries, backoff and a dead-letter table.
- **Supabase** provides Postgres, auth, row-level security and realtime updates for the
  approval dashboard.
- The LLM must return JSON matching `RecoveryDraft`; invalid output is retried, never sent.
- A person approves every email before it goes out.

## Alternatives considered
- Receive webhooks directly in n8n: quicker to wire up, but signature checks and duplicate
  handling are hard to unit-test there, and they're the parts that must not break.
- Supabase Edge Function receiver: fine, but adds Deno/TypeScript for one endpoint.
- Polling Stripe instead of webhooks: simpler to host, but slower and wastes API calls.
- Auto-send LLM emails: faster, but one bad email to a paying customer costs more than review time.

## Consequences
Two runtimes to operate (Python service and n8n). The `webhook_events` table doubles as a queue.
