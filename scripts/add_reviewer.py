"""Make an existing Supabase user a reviewer.

    DATABASE_URL=... uv run python scripts/add_reviewer.py someone@example.com

The user must exist first (Supabase dashboard > Authentication > Add user). Reviewers can
only be added with the database owner's connection: the API roles have no write access to
public.reviewers, so nobody can promote themselves from the browser.
"""

from __future__ import annotations

import os
import sys

import psycopg


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: add_reviewer.py EMAIL")
    email = sys.argv[1]
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        row = conn.execute(
            "insert into public.reviewers (user_id) select id from auth.users where email = %s "
            "on conflict do nothing returning user_id",
            (email,),
        ).fetchone()
        exists = conn.execute("select 1 from auth.users where email = %s", (email,)).fetchone()
    if not exists:
        raise SystemExit(f"No user {email}. Create it in Supabase > Authentication first.")
    print(f"{email} is {'now' if row else 'already'} a reviewer.")


if __name__ == "__main__":
    main()
