.PHONY: build run run-sqlite test

# The backend gets its own virtualenv, so the build needs only python3
# (with its venv module), not a pip or python on PATH.
PYTHON ?= python3
VENV := backend/.venv

build:
	test -x $(VENV)/bin/pip || $(PYTHON) -m venv $(VENV)
	$(VENV)/bin/pip install -r backend/requirements.txt
	cd frontend && npm install && npm run build

run: run-sqlite

# The internal user model's database. sqlite is the only adapter wired up so
# far (stdlib, no service to run), so `run` uses it. DB_PATH moves the file;
# DEV_MODE=0 turns dev mode (green border, seeded users) off.
run-sqlite:
	cd backend && DB_ADAPTER=sqlite .venv/bin/python app.py &
	cd frontend && npm run dev

test:
	$(VENV)/bin/pip install pytest
	cd backend && .venv/bin/python -m pytest -q tests
