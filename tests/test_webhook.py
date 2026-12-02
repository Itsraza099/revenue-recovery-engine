import json
import time

from fastapi.testclient import TestClient

from recovery.app import create_app
from recovery.signature import sign
from recovery.store import InMemoryEventStore

SECRET = "whsec_test"


def _post(client: TestClient, event: dict[str, object], secret: str = SECRET) -> tuple[int, str]:
    body = json.dumps(event).encode()
    headers = {"Stripe-Signature": sign(body, secret, int(time.time()))}
    resp = client.post("/webhooks/stripe", content=body, headers=headers)
    return resp.status_code, resp.json().get("status", resp.json().get("detail"))


def test_duplicate_event_is_stored_once() -> None:
    store = InMemoryEventStore()
    client = TestClient(create_app(store, SECRET))
    event: dict[str, object] = {"id": "evt_123", "type": "invoice.payment_failed", "data": {}}

    assert _post(client, event) == (200, "accepted")
    assert _post(client, event) == (200, "duplicate")
    assert len(store.events) == 1


def test_bad_signature_is_rejected_and_not_stored() -> None:
    store = InMemoryEventStore()
    client = TestClient(create_app(store, SECRET))
    status, _ = _post(client, {"id": "evt_1", "type": "invoice.payment_failed"}, "whsec_wrong")
    assert status == 400
    assert store.events == {}


def test_unhandled_event_type_is_ignored() -> None:
    store = InMemoryEventStore()
    client = TestClient(create_app(store, SECRET))
    assert _post(client, {"id": "evt_9", "type": "charge.refunded"}) == (200, "ignored")
    assert store.events == {}


def test_signed_garbage_is_rejected() -> None:
    client = TestClient(create_app(InMemoryEventStore(), SECRET))
    body = b'["not", "an", "event"]'
    headers = {"Stripe-Signature": sign(body, SECRET, int(time.time()))}
    assert client.post("/webhooks/stripe", content=body, headers=headers).status_code == 400


def test_app_refuses_to_start_without_a_secret() -> None:
    import pytest

    with pytest.raises(ValueError):
        create_app(InMemoryEventStore(), "")
