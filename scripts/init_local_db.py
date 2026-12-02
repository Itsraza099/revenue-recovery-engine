"""Create the schema in the local Postgres (docker compose), as Supabase would apply it.

    uv run python scripts/init_local_db.py [--reset]

Refuses to touch anything but localhost: on a real Supabase project, migrations are applied
with the Supabase CLI and local_stub.sql must never run.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import psycopg
from psycopg.conninfo import conninfo_to_dict

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="drop existing tables first")
    args = parser.parse_args()
    url = os.environ["DATABASE_URL"]
    if conninfo_to_dict(url).get("host") not in ("localhost", "127.0.0.1"):
        raise SystemExit("refusing: DATABASE_URL is not a local database")

    with psycopg.connect(url, autocommit=True) as conn:
        exists = conn.execute("select to_regclass('public.webhook_events')").fetchone()
        if exists and exists[0] and not args.reset:
            print("Schema already exists (use --reset to rebuild it).")
            return
        conn.execute("drop schema if exists public cascade; create schema public")
        conn.execute("drop schema if exists auth cascade")
        conn.execute((ROOT / "supabase/local_stub.sql").read_text())
        for migration in sorted((ROOT / "supabase/migrations").glob("*.sql")):
            conn.execute(migration.read_text())
            print(f"applied {migration.name}")


if __name__ == "__main__":
    main()
