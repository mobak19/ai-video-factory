# Known Limitations

1. **External Credentials**: Gemini API, Google Drive OAuth, YouTube Data API OAuth, and Telegram Bot Token are not supplied in this workspace; those integrations are verified via mock adapters (`MockTextAdapter`, `MockDriveClient`, `MockYouTubeClient`, `MockSilentTTSProvider`) until credentials are added to `.env`.
2. **Browser Video Providers**: No external AI video generation website is enabled by default (`automation_permission_verified: false` in `providers/providers.yaml`). Selectors must be configured and Terms of Service verified per provider before enabling.
3. **Host Node.js**: Node.js/npm is not installed on the local host; `dashboard/Dockerfile` builds the React+TypeScript+Tailwind app in Docker, while FastAPI serves `dashboard/fallback.html` when running locally without Node.
4. **Zero-Cost Cloud Hosting**: Most free PaaS tiers sleep or lack persistent disk/RAM for Chromium + FFmpeg; Oracle Cloud Always Free ARM or a self-hosted Linux host is recommended in `docs/COST_AND_LIMITATIONS.md`.
