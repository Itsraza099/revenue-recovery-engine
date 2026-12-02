"""Row-level security and column privileges, tested as the roles Supabase's API would use."""

import json
import uuid
from typing import Any

import psycopg
import pytest
from psycopg import errors
from psycopg.types.json import Jsonb

from tests.conftest import make_user

DRAFT = {"email_subject": "Payment failed", "email_body": "Hi {{update_link}}"}


@pytest.fixture
def case_id(db: psycopg.Connection[Any]) -> int:
    row = db.execute(
        "insert into public.recovery_cases (stripe_invoice_id, customer_email, amount_pence, "
        "draft) values ('in_1', 'a@b.example', 4900, %s) returning id",
        (Jsonb(DRAFT),),
    ).fetchone()
    assert row is not None
    return int(row["id"])


def as_user(conn: psycopg.Connection[Any], user_id: uuid.UUID | None) -> None:
    """Act as a signed-in user (or anonymous), the way Supabase sets up each API request."""
    conn.execute("set role " + ("authenticated" if user_id else "anon"))
    claims = json.dumps({"sub": str(user_id)} if user_id else {})
    conn.execute("select set_config('request.jwt.claims', %s, false)", (claims,))


def test_reviewers_see_cases_others_see_nothing(db: psycopg.Connection[Any], case_id: int) -> None:
    reviewer = make_user(db, reviewer=True)
    stranger = make_user(db, reviewer=False)

    as_user(db, reviewer)
    assert db.execute("select count(*) as n from public.recovery_cases").fetchone() == {"n": 1}
    as_user(db, stranger)
    assert db.execute("select count(*) as n from public.recovery_cases").fetchone() == {"n": 0}
    as_user(db, None)
    assert db.execute("select count(*) as n from public.recovery_cases").fetchone() == {"n": 0}


def test_reviewer_can_approve_a_pending_case(db: psycopg.Connection[Any], case_id: int) -> None:
    reviewer = make_user(db, reviewer=True)
    as_user(db, reviewer)
    updated = db.execute(
        "update public.recovery_cases set status = 'approved', reviewed_by = %s, "
        "reviewed_at = now(), final_body = 'Edited {{update_link}}' where id = %s returning id",
        (reviewer, case_id),
    ).fetchall()
    assert len(updated) == 1


def test_reviewer_cannot_sign_off_as_someone_else(
    db: psycopg.Connection[Any], case_id: int
) -> None:
    reviewer = make_user(db, reviewer=True)
    other = make_user(db, reviewer=True)
    as_user(db, reviewer)
    with pytest.raises(errors.InsufficientPrivilege):  # the policy's WITH CHECK fails
        db.execute(
            "update public.recovery_cases set status = 'approved', reviewed_by = %s where id = %s",
            (other, case_id),
        )


def test_reviewer_cannot_mark_a_case_sent_or_recovered(
    db: psycopg.Connection[Any], case_id: int
) -> None:
    reviewer = make_user(db, reviewer=True)
    as_user(db, reviewer)
    with pytest.raises(errors.InsufficientPrivilege):
        db.execute(
            "update public.recovery_cases set status = 'sent', reviewed_by = %s where id = %s",
            (reviewer, case_id),
        )


def test_decided_cases_are_locked(db: psycopg.Connection[Any], case_id: int) -> None:
    db.execute("update public.recovery_cases set status = 'rejected' where id = %s", (case_id,))
    reviewer = make_user(db, reviewer=True)
    as_user(db, reviewer)
    updated = db.execute(
        "update public.recovery_cases set status = 'approved', reviewed_by = %s where id = %s "
        "returning id",
        (reviewer, case_id),
    ).fetchall()
    assert updated == []  # the USING clause hides non-pending rows from updates


@pytest.mark.parametrize(
    "assignment",
    ["amount_pence = 1", "customer_email = 'attacker@evil.example'", "draft = '{}'"],
)
def test_reviewer_cannot_change_money_recipient_or_draft(
    db: psycopg.Connection[Any], case_id: int, assignment: str
) -> None:
    reviewer = make_user(db, reviewer=True)
    as_user(db, reviewer)
    with pytest.raises(errors.InsufficientPrivilege):  # column privileges, not RLS
        db.execute(f"update public.recovery_cases set {assignment} where id = %s", (case_id,))


def test_api_roles_cannot_touch_the_event_queue(db: psycopg.Connection[Any]) -> None:
    reviewer = make_user(db, reviewer=True)
    as_user(db, reviewer)
    for table in ("webhook_events", "dead_letter_events"):
        with pytest.raises(errors.InsufficientPrivilege):
            db.execute(f"select * from public.{table}")
    with pytest.raises(errors.InsufficientPrivilege):
        db.execute("insert into public.reviewers (user_id) values (%s)", (uuid.uuid4(),))
