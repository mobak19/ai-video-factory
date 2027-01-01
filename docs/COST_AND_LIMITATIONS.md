# Cost Analysis & Infrastructure Limitations

## 1. Selected Hosting Options & Honest Assessment
Running **Playwright + Chromium + FFmpeg + Background Workers + Persistent Storage** reliably in the cloud for **$0/month permanently** has real constraints:
- **Oracle Cloud Infrastructure (OCI) Always Free (ARM Ampere A1, up to 4 OCPUs / 24 GB RAM / 200 GB block storage)**: The strongest $0 option capable of running Docker Compose, PostgreSQL, FFmpeg, and Chromium 24/7. *Limitation*: Requires a credit/debit card for identity verification (no charge unless upgraded), and ARM capacity in some regions can be scarce.
- **GitHub Actions + Local/Free Backend**: FlowStack's `github_runner.py` can trigger scheduled workflows for free (public repos unlimited; private repos 2,000 min/month). *Limitation*: Ephemeral runners have no persistent browser profile storage across runs unless encrypted/synced.
- **Render / Railway / Fly.io Free Tiers**: Services sleep on inactivity, lack persistent disk on free tiers, or have 512 MB RAM limits—**insufficient for Chromium + FFmpeg**.

## 2. Expected Monthly Operating Cost
- **$0.00/month** when using:
  - Self-hosted / OCI Always Free / existing Linux host
  - Gemini API Free Tier (subject to rate limits & Google's current free tier terms)
  - Google Drive (15 GB free Google account)
  - YouTube Data API v3 (10,000 quota units/day free; 1 upload ≈ 1,600 units)
  - Telegram Bot API (free)

## 3. Budget Guard Enforcement
Configured in `.env`:
```env
MONTHLY_BUDGET_USD=0
ALLOW_PAID_SERVICES=false
STOP_ON_BILLABLE_USAGE=true
```
`Settings.is_billable_allowed()` blocks any paid provider when `ALLOW_PAID_SERVICES=false` and cannot be overridden by database or project settings.

## 4. Is One 60-Second Video/Day Sustainable at $0?
- **Video processing & publishing**: Yes — FFmpeg (1–2 vCPUs, 2 GB RAM) easily processes one 60s 1080×1920 Short in under 2 minutes.
- **AI Video Generation**: Depends entirely on external provider free tiers/credits. Free AI video websites frequently change quotas, require manual login, or prohibit automation. Use `MockVideoProvider` for testing and only enable verified compliant adapters.
