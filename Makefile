.PHONY: test run migrate backup

PYTHON ?= .venv/bin/python

test:
	PYTHONPATH=backend:. $(PYTHON) -m pytest tests/ -v

run:
	PYTHONPATH=backend:. $(PYTHON) -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

migrate:
	cd backend && PYTHONPATH=. ../$(PYTHON) -m alembic upgrade head

backup:
	./scripts/backup.sh
