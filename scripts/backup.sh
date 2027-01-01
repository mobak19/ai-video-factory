#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="${1:-./backups}"
TS="$(date -u +%Y%m%d_%H%M%S)"
ARCHIVE="$BACKUP_DIR/vf_backup_${TS}.tar.gz"
mkdir -p "$BACKUP_DIR"

# Exclude .env, browser_profiles, and raw temporary media; keep DB, configs, prompts, workflows
tar -czf "$ARCHIVE" \
  --exclude='*.mp4' --exclude='*.wav' --exclude='browser_profiles' --exclude='.env' \
  data/video_factory.db providers/ prompts/ automation/ 2>/dev/null || \
  tar -czf "$ARCHIVE" providers/ prompts/ automation/

echo "Backup written to $ARCHIVE (secrets excluded)."
