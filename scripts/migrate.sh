#!/usr/bin/env bash
set -euo pipefail
cd backend
PYTHONPATH=. ../.venv/bin/python -m alembic upgrade head
