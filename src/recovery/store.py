"""Store each webhook event exactly once.

Stripe delivers *at least once*: retries and network blips mean the same event can
arrive several times. Using Stripe's event id as an idempotency key, a duplicate is
acknowledged but never processed twice. In Postgres this is a unique constraint plus
``INSERT ... ON CONFLICT (stripe_event_id) DO NOTHING``.
"""

from __future__ import annotations

from typing import Any, Protocol

import psycopg
from psycopg.types.json import Jsonb


class EventStore(Protocol):
    def record_if_new(self, event_id: str, event_type: str, payload: dict[str, Any]) -> bool:
        """Save the event and return True, or return False if it was already saved."""
        ...


class InMemoryEventStore:
    """For unit tests of the receiver."""

    def __init__(self) -> None:
        self.events: dict[str, tuple[str, dict[str, Any]]] = {}

    def record_if_new(self, event_id: str, event_type: str, payload: dict[str, Any]) -> bool:
        if event_id in self.events:
            return False
        self.events[event_id] = (event_type, payload)
        return True


class PostgresEventStore:
    """Writes to public.webhook_events. Two concurrent deliveries of one event can't both win:
    the unique constraint decides, not a check-then-insert race."""

    def __init__(self, database_url: str) -> None:
        self.database_url = database_url

    def record_if_new(self, event_id: str, event_type: str, payload: dict[str, Any]) -> bool:
        with psycopg.connect(self.database_url, autocommit=True) as conn:
            row = conn.execute(
                "insert into public.webhook_events (stripe_event_id, event_type, payload) "
                "values (%s, %s, %s) on conflict (stripe_event_id) do nothing returning id",
                (event_id, event_type, Jsonb(payload)),
            ).fetchone()
        return row is not None
