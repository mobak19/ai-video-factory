#!/usr/bin/env bash
set -euo pipefail
URL="${1:-http://127.0.0.1:8000/api/v1/health}"
curl -fsS "$URL" | python3 -m json.tool
