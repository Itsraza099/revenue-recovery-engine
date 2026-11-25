"""Store each webhook event exactly once.

Stripe delivers *at least once*: retries and network blips mean the same event can
arrive several times. Using Stripe's event id as an idempotency key, a duplicate is
acknowledged but never processed twice. In Postgres this is a unique constraint plus
``INSERT ... ON CONFLICT (stripe_event_id) DO NOTHING``.
"""

from __future__ import annotations

from typing import Any, Protocol


class EventStore(Protocol):
    def record_if_new(self, event_id: str, event_type: str, payload: dict[str, Any]) -> bool:
        """Save the event and return True, or return False if it was already saved."""
        ...


class InMemoryEventStore:
    """For tests and local runs. The Postgres store replaces it in production."""

    def __init__(self) -> None:
        self.events: dict[str, tuple[str, dict[str, Any]]] = {}

    def record_if_new(self, event_id: str, event_type: str, payload: dict[str, Any]) -> bool:
        if event_id in self.events:
            return False
        self.events[event_id] = (event_type, payload)
        return True
