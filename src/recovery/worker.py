"""Process stored webhook events: draft recovery cases, close recovered ones, retry failures.

The webhook_events table is the queue. Each worker loop:

1. Claims the oldest *due* event with ``FOR UPDATE SKIP LOCKED``, so several workers can
   run side by side without two of them taking the same event.
2. Handles it inside a savepoint. Success marks it processed in the same transaction, so a
   crash mid-way leaves the event unprocessed and it is simply picked up again.
3. On failure, rolls back the handler's partial work, records the error and schedules a
   retry after 1, 5, then 25 minutes. After the last retry the event moves to
   dead_letter_events for a person to look at. Nothing is dropped silently.

Run it with ``python -m recovery.worker`` (DATABASE_URL must use the service role).
"""

from __future__ import annotations

import argparse
import logging
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from recovery.drafting import ClaudeDrafter, DraftContext, Drafter, TemplateDrafter

log = logging.getLogger("recovery.worker")

BACKOFF = (timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=25))
MAX_ATTEMPTS = len(BACKOFF) + 1  # the first try, then one per backoff step

Outcome = Literal["processed", "retry_scheduled", "dead_lettered"]
FailureLookup = Callable[[dict[str, Any]], str | None]


class PermanentError(Exception):
    """Retrying won't help (malformed event). Goes straight to the dead-letter table."""


@dataclass(frozen=True)
class Result:
    event_id: str
    event_type: str
    outcome: Outcome
    detail: str = ""


def failure_detail_from_invoice(invoice: dict[str, Any]) -> str | None:
    """The decline code, if the event carries an expanded payment intent.

    Plain webhooks don't expand it; enriching from the Stripe API is a pluggable lookup.
    """
    intent = invoice.get("payment_intent")
    if isinstance(intent, dict):
        error = intent.get("last_payment_error") or {}
        code = error.get("decline_code") or error.get("code")
        return str(code) if code else None
    return None


def _money(pence: int, currency: str) -> str:
    symbol = {"gbp": "£", "eur": "€", "usd": "$"}.get(currency.lower(), "")
    return f"{symbol}{pence / 100:,.2f}" if symbol else f"{pence / 100:,.2f} {currency.upper()}"


class Worker:
    def __init__(
        self,
        conn: psycopg.Connection[Any],
        drafter: Drafter,
        failure_lookup: FailureLookup = failure_detail_from_invoice,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.conn = conn
        self.drafter = drafter
        self.failure_lookup = failure_lookup
        self.clock = clock

    def process_next(self) -> Result | None:
        """Handle one due event. Returns None when nothing is due."""
        now = self.clock()
        with self.conn.transaction():
            event = self.conn.execute(
                """select id, stripe_event_id, event_type, payload, attempts
                   from public.webhook_events
                   where processed_at is null and dead_lettered_at is null
                     and next_attempt_at <= %s
                   order by next_attempt_at, id
                   limit 1
                   for update skip locked""",
                (now,),
            ).fetchone()
            if event is None:
                return None
            return self._run(event, now)

    def run_until_idle(self) -> list[Result]:
        results = []
        while (result := self.process_next()) is not None:
            results.append(result)
        return results

    def _run(self, event: dict[str, Any], now: datetime) -> Result:
        attempts = event["attempts"] + 1
        try:
            with self.conn.transaction():  # savepoint: a failure undoes only the handler
                detail = self._handle(event["event_type"], event["payload"], now)
        except Exception as exc:  # any failure is recorded; nothing is lost
            error = f"{type(exc).__name__}: {exc}"[:1000]
            permanent = isinstance(exc, PermanentError)
            if permanent or attempts >= MAX_ATTEMPTS:
                self.conn.execute(
                    "update public.webhook_events set attempts = %s, last_error = %s, "
                    "dead_lettered_at = %s where id = %s",
                    (attempts, error, now, event["id"]),
                )
                self.conn.execute(
                    "insert into public.dead_letter_events "
                    "(webhook_event_id, failed_at, attempts, error) values (%s, %s, %s, %s)",
                    (event["id"], now, attempts, error),
                )
                log.error(
                    "dead-lettered %s after %d attempts: %s",
                    event["stripe_event_id"],
                    attempts,
                    error,
                )
                return Result(event["stripe_event_id"], event["event_type"], "dead_lettered", error)
            retry_at = now + BACKOFF[attempts - 1]
            self.conn.execute(
                "update public.webhook_events set attempts = %s, last_error = %s, "
                "next_attempt_at = %s where id = %s",
                (attempts, error, retry_at, event["id"]),
            )
            log.warning(
                "attempt %d failed for %s, retrying at %s: %s",
                attempts,
                event["stripe_event_id"],
                retry_at.isoformat(),
                error,
            )
            return Result(event["stripe_event_id"], event["event_type"], "retry_scheduled", error)

        self.conn.execute(
            "update public.webhook_events set attempts = %s, last_error = null, "
            "processed_at = %s where id = %s",
            (attempts, now, event["id"]),
        )
        return Result(event["stripe_event_id"], event["event_type"], "processed", detail)

    def _handle(self, event_type: str, payload: dict[str, Any], now: datetime) -> str:
        invoice = (payload.get("data") or {}).get("object") or {}
        if not invoice.get("id"):
            raise PermanentError("event has no invoice object")
        if event_type == "invoice.payment_failed":
            return self._open_case(invoice)
        if event_type == "invoice.paid":
            return self._close_case(invoice, now)
        raise PermanentError(f"no handler for {event_type}")

    def _open_case(self, invoice: dict[str, Any]) -> str:
        email = invoice.get("customer_email")
        amount = invoice.get("amount_due")
        if not email or not isinstance(amount, int) or amount <= 0:
            raise PermanentError("invoice is missing customer_email or a positive amount_due")
        existing = self.conn.execute(
            "select status from public.recovery_cases where stripe_invoice_id = %s",
            (invoice["id"],),
        ).fetchone()
        if existing:
            # Stripe retries the card several times, each with its own payment_failed event.
            # One case per invoice: a reviewer shouldn't get four emails to approve.
            return f"case already open ({existing['status']})"

        currency = str(invoice.get("currency") or "gbp")
        next_retry = invoice.get("next_payment_attempt")
        failure = self.failure_lookup(invoice)
        ctx = DraftContext(
            customer_name=invoice.get("customer_name"),
            amount=_money(amount, currency),
            payment_attempt=invoice.get("attempt_count"),
            next_retry=datetime.fromtimestamp(next_retry, UTC).date().isoformat()
            if isinstance(next_retry, int)
            else None,
            failure_detail=failure,
        )
        draft = self.drafter.draft(ctx)  # may raise: retried by the caller
        self.conn.execute(
            """insert into public.recovery_cases
               (stripe_invoice_id, stripe_customer_id, customer_name, customer_email,
                amount_pence, currency, payment_attempt, failure_detail, draft)
               values (%s, %s, %s, %s, %s, %s, %s, %s, %s)
               on conflict (stripe_invoice_id) do nothing""",
            (
                invoice["id"],
                invoice.get("customer"),
                invoice.get("customer_name"),
                email,
                amount,
                currency,
                invoice.get("attempt_count"),
                failure,
                Jsonb(draft.model_dump(mode="json")),
            ),
        )
        return f"case opened ({draft.failure_reason}, {draft.urgency})"

    def _close_case(self, invoice: dict[str, Any], now: datetime) -> str:
        row = self.conn.execute(
            """update public.recovery_cases set status = 'recovered', recovered_at = %s
               where stripe_invoice_id = %s and status <> 'recovered'
               returning id""",
            (now, invoice["id"]),
        ).fetchone()
        return "case recovered" if row else "no open case"


def _drafter_from_env() -> Drafter:
    if os.environ.get("DRAFTER", "claude") == "template":
        return TemplateDrafter()
    return ClaudeDrafter()


def main() -> None:
    parser = argparse.ArgumentParser(description="Process stored Stripe events.")
    parser.add_argument("--once", action="store_true", help="drain due events, then exit")
    parser.add_argument("--interval", type=float, default=2.0, help="seconds between polls")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True, row_factory=dict_row) as conn:
        worker = Worker(conn, _drafter_from_env())
        while True:
            for r in worker.run_until_idle():
                log.info("%s %s: %s %s", r.event_type, r.event_id, r.outcome, r.detail)
            if args.once:
                return
            time.sleep(args.interval)


if __name__ == "__main__":
    main()
