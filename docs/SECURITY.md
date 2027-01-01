# Security Guide

1. **Secrets**: Stored only in `.env` (gitignored) or encrypted at rest using Fernet (`SECRET_KEY`).
2. **Log Redaction**: `app.core.logging.redact_secrets()` strips Bearer tokens, API keys, Google keys, and Telegram bot tokens from logs and error records.
3. **Telegram Authorization**: Only chat IDs listed in `TELEGRAM_ALLOWED_CHAT_IDS` can execute commands. No shell execution is exposed.
4. **Browser Profiles**: Excluded from Git (`.gitignore`) and backups (`scripts/backup.sh`). Never send cookies/tokens over Telegram.
5. **YouTube Safeguards**: Defaults to `YOUTUBE_VISIBILITY=PRIVATE` and `AUTO_PUBLISH_ENABLED=false`. Public publishing requires explicit confirmation.
