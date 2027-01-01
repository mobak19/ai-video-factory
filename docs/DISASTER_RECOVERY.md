# Disaster Recovery

## Automated Backups
Run `./scripts/backup.sh` (or schedule via cron). Backups archive the SQLite/PostgreSQL dump, `providers/`, `prompts/`, and `automation/` while **excluding** `.env`, `browser_profiles/`, and temporary media.

## Full Server Rebuild
1. Provision a new Linux host with Docker + FFmpeg.
2. Clone the repository and restore `.env` from your password manager.
3. Run `./scripts/restore.sh <backup.tar.gz>`.
4. Reconnect OAuth tokens (Google Drive, YouTube) and any manual browser sessions.
5. Start services (`docker compose up -d --build`) and verify `/api/v1/health`.
6. Watchdog (`workers/watchdog.py`) will automatically recover expired job leases and resume from the last checkpoints.
