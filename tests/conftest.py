"""Shared fixtures. Database tests use a throwaway `recovery_test` database, rebuilt from the
real migration for every test. Locally they skip without Postgres; in CI (REQUIRE_DB=1) they
fail instead."""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parents[1]
ADMIN_URL = os.environ.get(
    "TEST_ADMIN_URL", "postgresql://recovery:recovery@localhost:5434/postgres"
)
TEST_DB = "recovery_test"


@pytest.fixture(scope="session")
def database_url() -> str:
    try:
        with psycopg.connect(ADMIN_URL, autocommit=True, connect_timeout=3) as conn:
            if not conn.execute(
                "select 1 from pg_database where datname = %s", (TEST_DB,)
            ).fetchone():
                conn.execute(f"create database {TEST_DB}")
    except psycopg.OperationalError as exc:
        if os.environ.get("REQUIRE_DB"):
            raise
        pytest.skip(f"Postgres not available: {exc}")
    return make_conninfo(ADMIN_URL, dbname=TEST_DB)


@pytest.fixture
def db(database_url: str) -> Iterator[psycopg.Connection[Any]]:
    """A fresh schema from the real migration, and a service-level connection to it."""
    with psycopg.connect(database_url, autocommit=True, row_factory=dict_row) as conn:
        conn.execute("drop schema if exists public cascade; create schema public")
        conn.execute("drop schema if exists auth cascade")
        conn.execute((ROOT / "supabase/local_stub.sql").read_text())
        for migration in sorted((ROOT / "supabase/migrations").glob("*.sql")):
            conn.execute(migration.read_text())
        yield conn


def make_user(conn: psycopg.Connection[Any], *, reviewer: bool) -> uuid.UUID:
    user_id = uuid.uuid4()
    conn.execute("insert into auth.users (id, email) values (%s, %s)", (user_id, f"{user_id}@x"))
    if reviewer:
        conn.execute("insert into public.reviewers (user_id) values (%s)", (user_id,))
    return user_id


def invoice_event(
    event_id: str,
    invoice_id: str = "in_1",
    *,
    event_type: str = "invoice.payment_failed",
    amount: int = 4900,
    attempt: int = 1,
    name: str | None = "Acme Ltd",
    decline_code: str | None = "insufficient_funds",
) -> dict[str, Any]:
    invoice: dict[str, Any] = {
        "id": invoice_id,
        "object": "invoice",
        "customer": "cus_1",
        "customer_email": "billing@acme.example",
        "customer_name": name,
        "amount_due": amount,
        "currency": "gbp",
        "attempt_count": attempt,
        "next_payment_attempt": 1_767_225_600,
    }
    if decline_code:
        invoice["payment_intent"] = {
            "id": "pi_1",
            "last_payment_error": {"code": "card_declined", "decline_code": decline_code},
        }
    return {"id": event_id, "type": event_type, "data": {"object": invoice}}
