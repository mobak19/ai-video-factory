#!/usr/bin/env bash
set -euo pipefail

ARCHIVE="${1:-}"
if [ -z "$ARCHIVE" ] || [ ! -f "$ARCHIVE" ]; then
  echo "Usage: $0 <path-to-backup.tar.gz>"
  exit 1
fi

tar -xzf "$ARCHIVE" -C .
echo "Restored archive $ARCHIVE. Re-verify .env secrets and OAuth tokens before starting."
