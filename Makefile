.PHONY: install lint format typecheck test check db initdb serve worker simulate

install:
	uv sync

lint:
	uv run ruff check .
	uv run ruff format --check .

format:
	uv run ruff format .
	uv run ruff check --fix .

typecheck:
	uv run mypy

test:
	uv run pytest

check: lint typecheck test

# Local stack: Postgres standing in for Supabase, the receiver, the worker.
db:
	docker compose up -d postgres

initdb:
	uv run --env-file .env python scripts/init_local_db.py --reset

serve:
	uv run --env-file .env uvicorn recovery.app:_default_app --factory --port 8000

worker:
	uv run --env-file .env python -m recovery.worker

simulate:
	uv run --env-file .env python scripts/simulate.py
