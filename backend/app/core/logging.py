"""Structured JSON logging with secret redaction and correlation IDs."""

from __future__ import annotations

import contextvars
import json
import logging
import re
import sys
from datetime import datetime, timezone
from typing import Any, Dict, Optional

correlation_id_var: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("correlation_id", default=None)
project_id_var: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("project_id", default=None)

_SECRET_PATTERNS = [
    re.compile(r"(Bearer\s+)[A-Za-z0-9\-_\.=]+", re.IGNORECASE),
    re.compile(r"(api[_-]?key|token|secret|password|cookie|authorization)[\"']?\s*[:=]\s*[\"']?([^\s,\"'\}]+)", re.IGNORECASE),
    re.compile(r"AIza[0-9A-Za-z\-_]{20,}"),
    re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{30,}\b"),  # Telegram bot token
]


def redact_secrets(text: str) -> str:
    """Redact common secret patterns from log messages and stack traces."""
    if not text:
        return text
    result = text
    result = _SECRET_PATTERNS[0].sub(r"\1[REDACTED]", result)
    result = _SECRET_PATTERNS[1].sub(r"\1=[REDACTED]", result)
    result = _SECRET_PATTERNS[2].sub("[REDACTED_GOOGLE_KEY]", result)
    result = _SECRET_PATTERNS[3].sub("[REDACTED_TELEGRAM_TOKEN]", result)
    return result


class JsonFormatter(logging.Formatter):
    """Formats log records as single-line JSON with correlation context."""

    def __init__(self, service_name: str = "backend") -> None:
        super().__init__()
        self.service_name = service_name

    def format(self, record: logging.LogRecord) -> str:
        payload: Dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "service": getattr(record, "service", self.service_name),
            "logger": record.name,
            "event": getattr(record, "event", record.funcName),
            "message": redact_secrets(record.getMessage()),
            "request_id": getattr(record, "request_id", correlation_id_var.get()),
            "project_id": getattr(record, "project_id", project_id_var.get()),
            "job_id": getattr(record, "job_id", None),
            "scene_id": getattr(record, "scene_id", None),
            "provider_id": getattr(record, "provider_id", None),
            "worker_id": getattr(record, "worker_id", None),
            "duration_ms": getattr(record, "duration_ms", None),
        }
        if record.exc_info:
            payload["exception"] = redact_secrets(self.formatException(record.exc_info))
        # Remove None fields to keep logs compact
        clean = {k: v for k, v in payload.items() if v is not None}
        return json.dumps(clean, ensure_ascii=False)


def setup_logging(level: str = "INFO", service_name: str = "backend") -> None:
    """Configure root logger with structured JSON output."""
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter(service_name=service_name))
    root.handlers = [handler]
