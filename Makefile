.PHONY: install migrate downgrade revision dev lint typecheck test check redis-start

PYTHON := backend/.venv/bin/python
UVICORN := backend/.venv/bin/uvicorn
ALEMBIC := backend/.venv/bin/alembic
RUFF := backend/.venv/bin/ruff
MYPY := backend/.venv/bin/mypy
PYTEST := backend/.venv/bin/pytest

install:
	cd backend && /opt/homebrew/bin/python3.11 -m venv .venv && uv pip install --python .venv/bin/python -e ".[dev]"

migrate:
	cd backend && ../$(ALEMBIC) upgrade head

downgrade:
	cd backend && ../$(ALEMBIC) downgrade -1

revision:
	cd backend && ../$(ALEMBIC) revision --autogenerate -m "$(MSG)"

dev:
	cd backend && ../$(UVICORN) app.main:app --reload --port 8000

lint:
	cd backend && ../$(RUFF) check .

typecheck:
	cd backend && ../$(MYPY) app

test:
	cd backend && ../$(PYTEST) -v

check: lint typecheck test

redis-start:
	brew services start redis
