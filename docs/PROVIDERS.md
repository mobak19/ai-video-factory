# Providers Guide

## Text Providers
- **Gemini (`GeminiTextAdapter`)**: Uses official `google-genai` SDK (`GEMINI_API_KEY`). Set `TEXT_PROVIDER_MODE=gemini` when key is configured.
- **Mock (`MockTextAdapter`)**: Default when `TEXT_PROVIDER_MODE=mock`. Zero cost, deterministic JSON for testing.

## Video Providers
- **`mock_video` (`MockVideoProvider`)**: Enabled by default for end-to-end testing. Generates valid 1080×1920 H.264 MP4 clips via FFmpeg.
- **`browser_provider_template` (`BaseBrowserVideoProvider`)**: **Disabled by default** (`enabled: false`, `automation_permission_verified: false`).
  - Never implements CAPTCHA bypass, anti-bot evasion, or fingerprint spoofing.
  - Before enabling any real browser provider, verify its Terms of Service permit automated access, create its selector YAML, and perform an authorized headed login to populate `browser_profiles/<provider_id>`.
