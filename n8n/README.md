# n8n workflows

Exported workflow JSON goes in `workflows/`. Processing (drafting, retries, dead letters)
lives in the Python worker; see [decision 0002](../docs/decisions/0002-worker-in-python-n8n-for-delivery.md).
n8n handles delivery and alerting:

1. **Send approved emails.** When a case becomes `approved`, fill `{{update_link}}` with the
   invoice's Stripe-hosted payment page, send the reviewer's final wording, mark it `sent`.
2. **Alert on dead letters.** When a row lands in `dead_letter_events`, notify a person.

Never put API keys in exported JSON; use n8n credentials.
