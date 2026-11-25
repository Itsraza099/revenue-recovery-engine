"""Webhook receiver. Run locally with `make serve`, then forward events with the Stripe CLI:

stripe listen --forward-to localhost:8000/webhooks/stripe
"""

from __future__ import annotations

import json
import os
from typing import Any

from fastapi import FastAPI, HTTPException, Request

from recovery.signature import SignatureError, verify
from recovery.store import EventStore, InMemoryEventStore

HANDLED_TYPES = {"invoice.payment_failed", "invoice.paid", "customer.subscription.updated"}


def create_app(store: EventStore, webhook_secret: str) -> FastAPI:
    app = FastAPI(title="Revenue Recovery Engine")

    @app.post("/webhooks/stripe")
    async def stripe_webhook(request: Request) -> dict[str, str]:
        # Verify against the *raw* bytes: re-serialised JSON wouldn't match the signature.
        payload = await request.body()
        try:
            verify(payload, request.headers.get("Stripe-Signature"), webhook_secret)
        except SignatureError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        event: dict[str, Any] = json.loads(payload)
        if event.get("type") not in HANDLED_TYPES:
            return {"status": "ignored"}
        is_new = store.record_if_new(event["id"], event["type"], event)
        # Return 200 for duplicates too, or Stripe keeps retrying them.
        return {"status": "accepted" if is_new else "duplicate"}

    return app


def _default_app() -> FastAPI:
    return create_app(InMemoryEventStore(), os.environ.get("STRIPE_WEBHOOK_SECRET", ""))
