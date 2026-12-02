"""Webhook receiver. It does three things, fast: verify, store once, return 200.

Everything slow (the LLM, the database writes for cases) happens in the worker, so Stripe
never times out waiting and the receiver stays simple enough to trust.

Run locally with `make serve`, then forward events with the Stripe CLI:

    stripe listen --forward-to localhost:8000/webhooks/stripe
"""

from __future__ import annotations

import json
import os
from typing import Any

from fastapi import FastAPI, HTTPException, Request

from recovery.signature import SignatureError, verify
from recovery.store import EventStore, PostgresEventStore

HANDLED_TYPES = {"invoice.payment_failed", "invoice.paid"}


def create_app(store: EventStore, webhook_secret: str) -> FastAPI:
    if not webhook_secret:
        raise ValueError("a webhook signing secret is required")
    app = FastAPI(title="Revenue Recovery Engine")

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/webhooks/stripe")
    async def stripe_webhook(request: Request) -> dict[str, str]:
        # Verify against the *raw* bytes: re-serialised JSON wouldn't match the signature.
        payload = await request.body()
        try:
            verify(payload, request.headers.get("Stripe-Signature"), webhook_secret)
        except SignatureError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        try:
            event: dict[str, Any] = json.loads(payload)
            event_id, event_type = str(event["id"]), str(event["type"])
        except (ValueError, KeyError, TypeError) as exc:
            raise HTTPException(status_code=400, detail="not a Stripe event") from exc
        if event_type not in HANDLED_TYPES:
            return {"status": "ignored"}
        is_new = store.record_if_new(event_id, event_type, event)
        # Return 200 for duplicates too, or Stripe keeps retrying them.
        return {"status": "accepted" if is_new else "duplicate"}

    return app


def _default_app() -> FastAPI:
    return create_app(
        PostgresEventStore(os.environ["DATABASE_URL"]), os.environ["STRIPE_WEBHOOK_SECRET"]
    )
