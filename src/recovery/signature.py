"""Verify that a webhook really came from Stripe.

Stripe signs ``"{timestamp}.{raw body}"`` with HMAC-SHA256 using the endpoint's secret,
and sends ``Stripe-Signature: t=<timestamp>,v1=<hex signature>``. Anyone can POST to a
public URL, so an unsigned or wrongly signed request must be rejected. Checking the
timestamp also stops an attacker replaying an old, genuinely signed request.
"""

from __future__ import annotations

import hashlib
import hmac
import time

DEFAULT_TOLERANCE_SECONDS = 300


class SignatureError(Exception):
    """The request is not a valid, recent Stripe webhook."""


def sign(payload: bytes, secret: str, timestamp: int) -> str:
    """Compute a Stripe-style signature header (used by tests and local replay tools)."""
    mac = hmac.new(secret.encode(), f"{timestamp}.".encode() + payload, hashlib.sha256)
    return f"t={timestamp},v1={mac.hexdigest()}"


def verify(
    payload: bytes,
    header: str | None,
    secret: str,
    tolerance: int = DEFAULT_TOLERANCE_SECONDS,
    now: float | None = None,
) -> None:
    """Raise SignatureError unless ``header`` is a valid, recent signature of ``payload``."""
    if not header:
        raise SignatureError("missing Stripe-Signature header")
    parts: dict[str, list[str]] = {}
    for item in header.split(","):
        key, _, value = item.partition("=")
        parts.setdefault(key.strip(), []).append(value.strip())
    try:
        timestamp = int(parts["t"][0])
    except (KeyError, ValueError) as exc:
        raise SignatureError("no valid timestamp in header") from exc

    current = time.time() if now is None else now
    if abs(current - timestamp) > tolerance:
        raise SignatureError("timestamp outside tolerance (possible replay)")

    expected = sign(payload, secret, timestamp).split("v1=", 1)[1]
    # compare_digest takes the same time whether the first or last byte differs,
    # so an attacker can't guess the signature byte by byte from response timing.
    if not any(hmac.compare_digest(expected, sig) for sig in parts.get("v1", [])):
        raise SignatureError("signature does not match")
