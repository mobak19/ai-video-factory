#!/usr/bin/env bash
set -euo pipefail

echo "=== Autonomous AI Video Factory Installer ==="
if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env from .env.example — please update secrets before production use."
fi

mkdir -p data browser_profiles logs
if [ -x .venv/bin/python ]; then
  echo "Using existing .venv"
else
  python3 -m venv --without-pip .venv || true
  python3 -m pip --python .venv/bin/python install -r backend/requirements.txt
fi

echo "Installing FlowStack custom nodes if FlowStack is running..."
.venv/bin/python -c "from automation.flowstack_nodes.video_factory_nodes import install_into_flowstack; print(install_into_flowstack())" || true

echo "Installation complete. Run 'make run' or 'docker compose up -d --build'."
