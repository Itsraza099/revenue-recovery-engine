"""The worker against real Postgres: cases, retries with backoff, dead letters, concurrency."""

from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg
from psycopg.rows import dict_row

from recovery.drafting import DraftContext, DraftError, TemplateDrafter
from recovery.schemas import RecoveryDraft
from recovery.store import PostgresEventStore
from recovery.worker import BACKOFF, MAX_ATTEMPTS, Worker
from tests.conftest import invoice_event

# Just after the events are stored (they're due from their arrival time).
T0 = datetime.now(UTC).replace(microsecond=0) + timedelta(minutes=1)


class Clock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> datetime:
        return self.now


class FailingDrafter:
    """Fails the first `failures` calls, like a flaky API or a model returning bad JSON."""

    def __init__(self, failures: int) -> None:
        self.failures = failures
        self.calls = 0

    def draft(self, ctx: DraftContext) -> RecoveryDraft:
        self.calls += 1
        if self.calls <= self.failures:
            raise DraftError("draft failed validation: missing {{update_link}}")
        return TemplateDrafter().draft(ctx)


def store(database_url: str, *events: dict[str, Any]) -> None:
    s = PostgresEventStore(database_url)
    for e in events:
        s.record_if_new(e["id"], e["type"], e)


def test_duplicate_delivery_is_stored_once(db: psycopg.Connection[Any], database_url: str) -> None:
    s = PostgresEventStore(database_url)
    event = invoice_event("evt_1")
    assert s.record_if_new("evt_1", event["type"], event) is True
    assert s.record_if_new("evt_1", event["type"], event) is False
    assert db.execute("select count(*) as n from public.webhook_events").fetchone() == {"n": 1}


def test_failed_payment_opens_one_case(db: psycopg.Connection[Any], database_url: str) -> None:
    # Stripe retries the card: two failure events for the same invoice.
    store(database_url, invoice_event("evt_1"), invoice_event("evt_2", attempt=2))
    results = Worker(db, TemplateDrafter()).run_until_idle()

    assert [r.outcome for r in results] == ["processed", "processed"]
    assert results[1].detail == "case already open (pending_review)"
    case = db.execute("select * from public.recovery_cases").fetchone()
    assert case is not None
    assert case["amount_pence"] == 4900 and case["status"] == "pending_review"
    assert case["failure_detail"] == "insufficient_funds"
    assert case["draft"]["failure_reason"] == "insufficient_funds"
    assert "{{update_link}}" in case["draft"]["email_body"]


def test_retries_back_off_then_succeed(db: psycopg.Connection[Any], database_url: str) -> None:
    store(database_url, invoice_event("evt_1"))
    clock = Clock()
    worker = Worker(db, FailingDrafter(failures=2), clock=clock)

    r1 = worker.process_next()
    assert r1 is not None and r1.outcome == "retry_scheduled"
    assert worker.process_next() is None  # not due yet: waiting out the backoff

    clock.now = T0 + BACKOFF[0]
    r2 = worker.process_next()
    assert r2 is not None and r2.outcome == "retry_scheduled"
    row = db.execute("select attempts, next_attempt_at from public.webhook_events").fetchone()
    assert row == {"attempts": 2, "next_attempt_at": T0 + BACKOFF[0] + BACKOFF[1]}

    clock.now += BACKOFF[1]
    r3 = worker.process_next()
    assert r3 is not None and r3.outcome == "processed"
    assert db.execute("select count(*) as n from public.recovery_cases").fetchone() == {"n": 1}


def test_failed_attempts_leave_no_partial_work(
    db: psycopg.Connection[Any], database_url: str
) -> None:
    store(database_url, invoice_event("evt_1"))
    Worker(db, FailingDrafter(failures=1)).process_next()
    assert db.execute("select count(*) as n from public.recovery_cases").fetchone() == {"n": 0}
    event = db.execute("select last_error, processed_at from public.webhook_events").fetchone()
    assert event is not None and "update_link" in event["last_error"]
    assert event["processed_at"] is None


def test_gives_up_into_the_dead_letter_table(
    db: psycopg.Connection[Any], database_url: str
) -> None:
    store(database_url, invoice_event("evt_1"))
    clock = Clock()
    worker = Worker(db, FailingDrafter(failures=99), clock=clock)

    outcomes = []
    for _ in range(MAX_ATTEMPTS):
        result = worker.process_next()
        assert result is not None
        outcomes.append(result.outcome)
        clock.now += timedelta(hours=1)
    assert outcomes == ["retry_scheduled"] * (MAX_ATTEMPTS - 1) + ["dead_lettered"]
    assert worker.process_next() is None  # never picked up again

    dead = db.execute("select attempts, error from public.dead_letter_events").fetchone()
    assert dead is not None and dead["attempts"] == MAX_ATTEMPTS
    assert "DraftError" in dead["error"]


def test_malformed_events_dead_letter_immediately(
    db: psycopg.Connection[Any], database_url: str
) -> None:
    store(database_url, invoice_event("evt_1", amount=0))
    result = Worker(db, TemplateDrafter()).process_next()
    assert result is not None and result.outcome == "dead_lettered"
    assert "positive amount_due" in result.detail


def test_paid_invoice_closes_the_case(db: psycopg.Connection[Any], database_url: str) -> None:
    store(
        database_url,
        invoice_event("evt_1"),
        invoice_event("evt_2", event_type="invoice.paid"),
    )
    Worker(db, TemplateDrafter()).run_until_idle()
    case = db.execute("select status, recovered_at from public.recovery_cases").fetchone()
    assert case is not None and case["status"] == "recovered" and case["recovered_at"]


def test_two_workers_never_take_the_same_event(
    db: psycopg.Connection[Any], database_url: str
) -> None:
    store(database_url, invoice_event("evt_1", "in_1"), invoice_event("evt_2", "in_2"))
    # Worker A claims the first event and holds its lock (transaction still open).
    with psycopg.connect(database_url, row_factory=dict_row) as a:
        claimed = a.execute(
            "select stripe_event_id from public.webhook_events where processed_at is null "
            "order by id limit 1 for update skip locked"
        ).fetchone()
        assert claimed == {"stripe_event_id": "evt_1"}
        # Worker B skips the locked row and takes the next one instead of waiting.
        with psycopg.connect(database_url, autocommit=True, row_factory=dict_row) as b:
            result = Worker(b, TemplateDrafter()).process_next()
            assert result is not None and result.event_id == "evt_2"
            assert Worker(b, TemplateDrafter()).process_next() is None
        a.rollback()
