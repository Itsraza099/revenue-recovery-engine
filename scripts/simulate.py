"""Send realistic, correctly signed Stripe events to the receiver, no Stripe account needed.

    uv run python scripts/simulate.py            # receiver must be running (make serve)

Sends a batch of failed payments, then the awkward cases a real integration meets:
a duplicate delivery, a request with a forged signature, a replayed old request, and a
customer whose retry succeeded (invoice.paid). Prints what the receiver said to each.
"""

from __future__ import annotations

import json
import os
import random
import time
import urllib.request
from typing import Any
from urllib.error import HTTPError

from recovery.signature import sign

URL = os.environ.get("RECEIVER_URL", "http://localhost:8000/webhooks/stripe")
SECRET = os.environ.get("STRIPE_WEBHOOK_SECRET", "whsec_local_demo")

CUSTOMERS = [
    ("Acme Analytics Ltd", 4900, "insufficient_funds"),
    ("Bluebell Bakery", 1900, "expired_card"),
    ("Harbour Lights Cafe", 9900, "authentication_required"),
    ("Kestrel Joinery", 4900, "generic_decline"),
    ("Oakridge Dental", 19900, None),
]


def invoice(
    n: int, name: str, amount: int, decline: str | None, attempt: int = 1
) -> dict[str, Any]:
    obj: dict[str, Any] = {
        "id": f"in_demo_{n:03d}",
        "object": "invoice",
        "customer": f"cus_demo_{n:03d}",
        "customer_email": f"billing@{name.split()[0].lower()}.example",
        "customer_name": name,
        "amount_due": amount,
        "currency": "gbp",
        "attempt_count": attempt,
        "next_payment_attempt": int(time.time()) + 3 * 86400 if attempt < 4 else None,
        "hosted_invoice_url": f"https://invoice.stripe.com/i/demo_{n:03d}",
    }
    if decline:
        # What the event looks like once enriched with the payment intent's decline code.
        obj["payment_intent"] = {
            "id": f"pi_demo_{n:03d}",
            "last_payment_error": {"code": "card_declined", "decline_code": decline},
        }
    return obj


def event(event_type: str, obj: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": f"evt_demo_{random.getrandbits(40):010x}",
        "object": "event",
        "type": event_type,
        "created": int(time.time()),
        "livemode": False,
        "data": {"object": obj},
    }


def post(body: bytes, header: str) -> str:
    request = urllib.request.Request(
        URL,
        data=body,
        method="POST",
        headers={"Content-Type": "application/json", "Stripe-Signature": header},
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as resp:
            return f"{resp.status} {json.loads(resp.read())['status']}"
    except HTTPError as exc:
        return f"{exc.code} {json.loads(exc.read())['detail']}"


def send(label: str, evt: dict[str, Any], *, secret: str = SECRET, age: int = 0) -> bytes:
    body = json.dumps(evt).encode()
    print(f"  {label:<44} -> {post(body, sign(body, secret, int(time.time()) - age))}")
    return body


def main() -> None:
    print("Failed payments:")
    first = None
    for n, (name, amount, decline) in enumerate(CUSTOMERS, start=1):
        evt = event("invoice.payment_failed", invoice(n, name, amount, decline))
        send(f"{name} (£{amount / 100:.2f})", evt)
        first = first or evt

    print("\nThe awkward cases:")
    assert first is not None
    send("Same event delivered again", first)
    send(
        "Forged signature",
        event("invoice.payment_failed", invoice(99, "Mallory", 100, None)),
        secret="whsec_wrong",
    )
    send("Genuine signature, but 10 minutes old", first, age=600)
    send(
        "Card retried and failed again (attempt 2)",
        event("invoice.payment_failed", invoice(1, *CUSTOMERS[0][:2], CUSTOMERS[0][2], attempt=2)),
    )
    send(
        "Bluebell's retry succeeded (invoice.paid)",
        event("invoice.paid", invoice(2, *CUSTOMERS[1])),
    )
    send("An event type we don't handle", event("customer.created", {"id": "cus_x"}))


if __name__ == "__main__":
    main()
