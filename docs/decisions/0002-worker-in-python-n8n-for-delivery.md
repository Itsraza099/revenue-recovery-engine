# 0002. Processing in a Python worker; n8n for delivery and alerts

- Status: Accepted (amends 0001)
- Date: 2026-12-02

## Context
Decision 0001 put the slow steps (LLM call, case creation, retries, dead letters) in n8n.
Building it showed that these are exactly the steps where correctness matters most: an
event must never be processed twice, a failed attempt must leave no half-written case, and
nothing may disappear after the last retry. Those guarantees need transactions and tests.

## Decision
- A small **Python worker** owns processing. The `webhook_events` table is the queue; the
  worker claims due rows with `FOR UPDATE SKIP LOCKED`, handles each inside a savepoint,
  and retries after 1, 5 and 25 minutes before moving the event to `dead_letter_events`.
- The LLM draft is validated twice: by structured outputs on the API side, and by Pydantic
  (including rules a JSON schema can't express: the link placeholder, no URLs).
- **n8n** keeps the integration work it is good at: sending approved emails and alerting a
  person when something lands in the dead-letter table.

## Alternatives considered
- Everything in n8n (0001): fastest to wire, but retries, idempotency and partial-failure
  rollback would live in nodes that can't be unit-tested or run in CI.
- A message broker (SQS, RabbitMQ): a better queue at scale, but one more system to run
  for a volume Postgres handles comfortably. The table-as-queue can be swapped later.

## Consequences
Every processing guarantee is covered by tests against real Postgres in CI. The LLM call
happens while the event's row lock is held; that's fine at this volume (seconds per event),
but at high volume a lease column would replace the long transaction.
