"""Fill (or refill) a database with simulated failed payments, processed by the real worker.

    DATABASE_URL=... uv run python scripts/seed_demo.py [--reset]

Skips the HTTP receiver and stores the events directly (the receiver is tested elsewhere),
then runs the worker, so the cases have real drafts: Claude's if DRAFTER=claude and an API
key is set, otherwise the template's. --reset clears cases and events first: use it to put a
public demo back to its starting state.
"""

from __future__ import annotations

import argparse
import os

import psycopg
from psycopg.rows import dict_row
from simulate import CUSTOMERS, event, invoice  # sibling script (scripts/ is on sys.path)

from recovery.store import PostgresEventStore
from recovery.worker import Worker, _drafter_from_env


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="delete existing cases and events")
    args = parser.parse_args()
    url = os.environ["DATABASE_URL"]

    if args.reset:
        with psycopg.connect(url, autocommit=True) as conn:
            conn.execute(
                "truncate public.recovery_cases, public.dead_letter_events, "
                "public.webhook_events restart identity"
            )
        print("Cleared cases and events.")

    store = PostgresEventStore(url)
    for n, (name, amount, decline) in enumerate(CUSTOMERS, start=1):
        evt = event("invoice.payment_failed", invoice(n, name, amount, decline))
        store.record_if_new(evt["id"], evt["type"], evt)
    paid = event("invoice.paid", invoice(2, *CUSTOMERS[1]))
    store.record_if_new(paid["id"], paid["type"], paid)

    with psycopg.connect(url, autocommit=True, row_factory=dict_row) as conn:
        for r in Worker(conn, _drafter_from_env()).run_until_idle():
            print(f"{r.event_type:<24} {r.outcome:<16} {r.detail}")


if __name__ == "__main__":
    main()
