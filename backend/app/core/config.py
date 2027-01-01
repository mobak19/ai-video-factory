"""Application configuration with environment restrictions and budget guard."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List
from zoneinfo import ZoneInfo

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment and .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # App
    APP_ENV: str = "development"
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    LOG_LEVEL: str = "INFO"

    # Database
    DATABASE_URL: str = "sqlite+aiosqlite:///./data/video_factory.db"

    # Security
    SECRET_KEY: str = "dev-insecure-secret-key-change-in-production"
    INTERNAL_API_KEY: str = "dev-internal-api-key-change-me"
    ADMIN_USERNAME: str = "admin"
    ADMIN_PASSWORD: str = "admin-change-me"
    WEBHOOK_SECRET: str = "dev-webhook-secret-change-me"

    # Budget Guard (strictly enforced at environment level)
    MONTHLY_BUDGET_USD: float = 0.0
    ALLOW_PAID_SERVICES: bool = False
    STOP_ON_BILLABLE_USAGE: bool = True

    # Scheduling
    TIMEZONE: str = "Africa/Cairo"
    DAILY_VIDEO_TARGET: int = 1
    SCHEDULE_TIME: str = "10:00"
    MAX_CONCURRENT_PROJECTS: int = 1
    MAX_CONCURRENT_GENERATIONS: int = 1

    # Video defaults
    TARGET_VIDEO_DURATION: int = 60
    MIN_VIDEO_DURATION: int = 30
    MAX_VIDEO_DURATION: int = 60
    VIDEO_WIDTH: int = 1080
    VIDEO_HEIGHT: int = 1920
    VIDEO_FPS: int = 30
    VIDEO_CRF: int = 20
    VIDEO_PRESET: str = "medium"

    # Quality & Publishing
    AUTO_PUBLISH_MIN_SCORE: int = 85
    REVIEW_MIN_SCORE: int = 65
    AUTO_PUBLISH_ENABLED: bool = False
    YOUTUBE_VISIBILITY: str = "PRIVATE"

    # Storage & Retention
    DATA_DIR: str = "./data"
    DRIVE_WARNING_PERCENT: int = 80
    LOCAL_DISK_WARNING_PERCENT: int = 80
    LOCAL_DISK_CRITICAL_PERCENT: int = 95
    RAW_ASSET_RETENTION_DAYS: int = 30
    TEMP_FILE_RETENTION_HOURS: int = 24
    AUTO_DELETE_LOCAL_VERIFIED_FILES: bool = True
    AUTO_DELETE_DRIVE_FILES: bool = False

    # AI Text
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    TEXT_PROVIDER_MODE: str = "mock"  # "gemini" | "mock"

    # Text-to-Speech
    TTS_PROVIDER: str = "mock"  # "edge" | "mock"
    TTS_VOICE: str = "en-US-AndrewNeural"

    # Telegram
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_ALLOWED_CHAT_IDS: str = ""
    TELEGRAM_NOTIFY_LEVELS: str = "INFO,WARNING,ERROR,CRITICAL"

    # Google Drive & YouTube
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = "http://localhost:8000/api/v1/auth/google/callback"
    GOOGLE_DRIVE_ROOT_FOLDER: str = "AI_Video_Factory"
    GOOGLE_DRIVE_TOKEN_PATH: str = ""  # Path to token JSON; if empty, auto-detects from gdrive env
    YOUTUBE_CLIENT_ID: str = ""
    YOUTUBE_CLIENT_SECRET: str = ""
    YOUTUBE_REDIRECT_URI: str = "http://localhost:8000/api/v1/auth/youtube/callback"

    # FlowStack
    FLOWSTACK_URL: str = "http://127.0.0.1:5678"
    FLOWSTACK_DB_PATH: str = "~/.n8n-skill/workflows.db"

    # Browser
    BROWSER_HEADLESS: bool = True
    BROWSER_PROFILES_DIR: str = "./browser_profiles"
    PLAYWRIGHT_TIMEOUT_MS: int = 60000

    @field_validator("TIMEZONE")
    @classmethod
    def validate_timezone(cls, v: str) -> str:
        ZoneInfo(v)  # raises ZoneInfoNotFoundError if invalid
        return v

    @field_validator("YOUTUBE_VISIBILITY")
    @classmethod
    def validate_visibility(cls, v: str) -> str:
        upper = v.upper()
        if upper not in {"PRIVATE", "UNLISTED", "PUBLIC", "SCHEDULED"}:
            raise ValueError("YOUTUBE_VISIBILITY must be PRIVATE, UNLISTED, PUBLIC, or SCHEDULED")
        return upper

    @property
    def data_path(self) -> Path:
        p = Path(self.DATA_DIR).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def allowed_telegram_chats(self) -> List[int]:
        if not self.TELEGRAM_ALLOWED_CHAT_IDS.strip():
            return []
        return [int(x.strip()) for x in self.TELEGRAM_ALLOWED_CHAT_IDS.split(",") if x.strip()]

    @property
    def notify_levels(self) -> List[str]:
        return [x.strip().upper() for x in self.TELEGRAM_NOTIFY_LEVELS.split(",") if x.strip()]

    def is_billable_allowed(self, estimated_cost_usd: float = 0.0) -> bool:
        """Enforce environment-level budget guard. Cannot be overridden by DB or project settings."""
        if estimated_cost_usd <= 0.0:
            return True
        if not self.ALLOW_PAID_SERVICES:
            return False
        if self.STOP_ON_BILLABLE_USAGE and estimated_cost_usd > self.MONTHLY_BUDGET_USD:
            return False
        return True


@lru_cache
def get_settings() -> Settings:
    return Settings()
