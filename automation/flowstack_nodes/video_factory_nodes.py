"""Custom FlowStack (n8n-skill) nodes for the Autonomous AI Video Factory.

These nodes integrate with /home/mohamed/n8n-skill/python/core/node.py so
FlowStack workflows can orchestrate the Video Factory Backend API.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Dict, List


VIDEO_FACTORY_CUSTOM_NODES: List[Dict[str, Any]] = [
    {
        "key": "vf_check_system",
        "label": "VF: Check System Status",
        "description": "Check Video Factory system mode, disk space, and provider health",
        "icon": "🩺",
        "color": "#10b981",
        "group": "Video Factory",
        "fields": [
            {"k": "backend_url", "label": "Backend URL", "type": "text", "def": "http://127.0.0.1:8000"},
            {"k": "api_key", "label": "Internal API Key", "type": "text", "def": "{{ secrets.INTERNAL_API_KEY }}"},
        ],
    },
    {
        "key": "vf_create_project",
        "label": "VF: Create & Start Project",
        "description": "Reserve an unused idea, create a project, and start script generation",
        "icon": "🎬",
        "color": "#6366f1",
        "group": "Video Factory",
        "fields": [
            {"k": "backend_url", "label": "Backend URL", "type": "text", "def": "http://127.0.0.1:8000"},
            {"k": "api_key", "label": "Internal API Key", "type": "text", "def": "{{ secrets.INTERNAL_API_KEY }}"},
            {"k": "target_duration", "label": "Target Duration (s)", "type": "number", "def": 60},
        ],
    },
    {
        "key": "vf_dispatch_webhook",
        "label": "VF: Dispatch Pipeline Event",
        "description": "Send an idempotent job/event webhook to the Video Factory backend",
        "icon": "⚡",
        "color": "#f59e0b",
        "group": "Video Factory",
        "fields": [
            {"k": "backend_url", "label": "Backend URL", "type": "text", "def": "http://127.0.0.1:8000"},
            {"k": "api_key", "label": "Internal API Key", "type": "text", "def": "{{ secrets.INTERNAL_API_KEY }}"},
            {"k": "event", "label": "Event Name", "type": "text", "def": "GENERATE_SCRIPT"},
            {"k": "job_type", "label": "Job Type", "type": "text", "def": "GENERATE_SCRIPT"},
        ],
    },
    {
        "key": "vf_daily_report",
        "label": "VF: Generate Daily Report",
        "description": "Fetch the daily Video Factory report for Telegram/Drive",
        "icon": "📊",
        "color": "#06b6d4",
        "group": "Video Factory",
        "fields": [
            {"k": "backend_url", "label": "Backend URL", "type": "text", "def": "http://127.0.0.1:8000"},
            {"k": "api_key", "label": "Internal API Key", "type": "text", "def": "{{ secrets.INTERNAL_API_KEY }}"},
        ],
    },
    {
        "key": "vf_telegram_notify",
        "label": "VF: Telegram Notify",
        "description": "Send a status or alert message via Telegram Bot API",
        "icon": "✈️",
        "color": "#3b82f6",
        "group": "Video Factory",
        "fields": [
            {"k": "bot_token", "label": "Bot Token", "type": "text", "def": "{{ secrets.TELEGRAM_BOT_TOKEN }}"},
            {"k": "chat_id", "label": "Chat ID", "type": "text", "def": "{{ secrets.TELEGRAM_CHAT_ID }}"},
            {"k": "message", "label": "Message", "type": "text", "def": "Video Factory update"},
        ],
    },
]


def call_backend(url: str, method: str, api_key: str, payload: Dict[str, Any] | None = None) -> Dict[str, Any]:
    """Stdlib HTTP helper usable both locally and in FlowStack's github_runner."""
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if api_key:
        req.add_header("X-Internal-API-Key", api_key)
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw else {}


def install_into_flowstack(flowstack_url: str = "http://127.0.0.1:5678") -> Dict[str, Any]:
    """Register Video Factory custom nodes into a running FlowStack instance."""
    installed = []
    errors = []
    for node_def in VIDEO_FACTORY_CUSTOM_NODES:
        try:
            req = urllib.request.Request(
                f"{flowstack_url.rstrip('/')}/api/node-types",
                data=json.dumps(node_def).encode("utf-8"),
                method="POST",
            )
            req.add_header("Content-Type", "application/json")
            with urllib.request.urlopen(req, timeout=10) as resp:
                installed.append(json.loads(resp.read().decode("utf-8")))
        except Exception as exc:
            errors.append({"key": node_def["key"], "error": str(exc)})
    return {"installed": installed, "errors": errors}
