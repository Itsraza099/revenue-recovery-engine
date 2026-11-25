# n8n workflows

Exported workflow JSON goes in `workflows/`. Planned flow:

1. Poll `webhook_events` where `processed_at is null` (or trigger from a Postgres notification).
2. For `invoice.payment_failed`: call Claude with the `RecoveryDraft` JSON schema, validate the reply.
3. Insert a `recovery_cases` row with status `pending_review`.
4. On error: retry with exponential backoff (1 min, 5 min, 25 min), then write to
   `dead_letter_events`.
5. When a case becomes `approved`: send the email and mark it `sent`.

Never put API keys in exported JSON; use n8n credentials.
