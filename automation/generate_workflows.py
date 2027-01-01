"""Generate all 17 modular FlowStack-compatible workflow JSON files in automation/workflows/."""

from __future__ import annotations

import json
from pathlib import Path

WORKFLOWS = [
    ("01_daily_scheduler", "Daily Video Factory Scheduler", "trigger", "/api/v1/projects", "POST"),
    ("02_new_project_creation", "New Project Creation", "webhook", "/api/v1/projects", "POST"),
    ("03_script_generation", "Script Generation", "webhook", "/api/v1/webhooks/automation", "POST"),
    ("04_scene_planning", "Scene Planning", "webhook", "/api/v1/webhooks/automation", "POST"),
    ("05_video_generation_dispatch", "Video Generation Dispatch", "webhook", "/api/v1/webhooks/automation", "POST"),
    ("06_generation_completion", "Generation Completion Handler", "webhook", "/api/v1/webhooks/automation", "POST"),
    ("07_scene_regeneration", "Targeted Scene Regeneration", "webhook", "/api/v1/webhooks/automation", "POST"),
    ("08_video_processing", "FFmpeg Video & Audio Processing", "webhook", "/api/v1/webhooks/automation", "POST"),
    ("09_quality_validation", "Video Quality Validation", "webhook", "/api/v1/webhooks/automation", "POST"),
    ("10_google_drive_sync", "Google Drive Synchronization", "webhook", "/api/v1/webhooks/automation", "POST"),
    ("11_metadata_generation", "Metadata & Thumbnail Generation", "webhook", "/api/v1/webhooks/automation", "POST"),
    ("12_youtube_publishing", "YouTube Shorts Publishing", "webhook", "/api/v1/webhooks/automation", "POST"),
    ("13_telegram_notifications", "Telegram Notifications", "webhook", "/api/v1/webhooks/automation", "POST"),
    ("14_error_handling", "Centralized Error Handling", "webhook", "/api/v1/errors", "GET"),
    ("15_daily_reporting", "Daily Factory Report", "trigger", "/api/v1/reports/daily", "GET"),
    ("16_watchdog_monitoring", "Watchdog Health Monitor", "trigger", "/api/v1/health", "GET"),
    ("17_pause_and_resume", "System Pause & Resume", "manual", "/api/v1/system/status", "GET"),
]


def build_workflow(wid: str, name: str, trigger_type: str, endpoint: str, method: str) -> dict:
    return {
        "id": f"wf_{wid}",
        "name": name,
        "description": f"FlowStack modular workflow for {name}",
        "nodes": {
            "n1": {
                "id": "n1",
                "type": "trigger",
                "label": "Trigger" if trigger_type == "trigger" else "Manual/Webhook Trigger",
                "name": "start",
                "parameters": {"interval_minutes": 1440 if "daily" in wid else 5, "mode": trigger_type},
                "position": {"x": 100, "y": 160},
                "enabled": True,
            },
            "n2": {
                "id": "n2",
                "type": "http",
                "label": f"Backend {method} {endpoint}",
                "name": "backend_call",
                "parameters": {
                    "url": f"http://127.0.0.1:8000{endpoint}",
                    "method": method,
                    "timeout": 30,
                    "headers": {"X-Internal-API-Key": "{{ secrets.INTERNAL_API_KEY }}"},
                },
                "position": {"x": 380, "y": 160},
                "enabled": True,
            },
        },
        "connections": {
            "n1": [
                {
                    "from_node_id": "n1",
                    "from_port": "output",
                    "to_node_id": "n2",
                    "to_port": "input",
                    "label": "",
                }
            ]
        },
    }


def main() -> None:
    out_dir = Path(__file__).resolve().parent / "workflows"
    out_dir.mkdir(parents=True, exist_ok=True)
    for wid, name, ttype, endpoint, method in WORKFLOWS:
        wf = build_workflow(wid, name, ttype, endpoint, method)
        (out_dir / f"{wid}.json").write_text(json.dumps(wf, indent=2), encoding="utf-8")
    print(f"Generated {len(WORKFLOWS)} FlowStack workflows in {out_dir}")


if __name__ == "__main__":
    main()
