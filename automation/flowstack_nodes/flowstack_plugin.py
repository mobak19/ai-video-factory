"""FlowStack Python ActionNode handlers for Video Factory.

Loadable by /home/mohamed/n8n-skill via register_video_factory_nodes(registry).
"""

from __future__ import annotations

import json
import os
import urllib.request
from typing import Any, Dict

from automation.flowstack_nodes.video_factory_nodes import call_backend


def register_video_factory_nodes(registry: Any, base_node_cls: Any) -> None:
    """Register Video Factory ActionNode subclasses into a FlowStack NodeRegistry."""

    class VFBackendCallNode(base_node_cls):
        def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
            params = getattr(self.node, "parameters", {}) or {}
            backend_url = params.get("backend_url") or os.getenv("VF_BACKEND_URL", "http://127.0.0.1:8000")
            api_key = params.get("api_key") or os.getenv("INTERNAL_API_KEY", "")
            endpoint = params.get("endpoint", "/api/v1/system/status")
            method = params.get("method", "GET").upper()
            payload = input_data if method in {"POST", "PATCH", "PUT"} else None
            try:
                res = call_backend(f"{backend_url.rstrip('/')}{endpoint}", method, api_key, payload)
                return {"success": True, "data": res}
            except Exception as exc:
                return {"success": False, "error": str(exc)}

    # Register under ACTION if NodeType.ACTION is provided
    try:
        from core.node import NodeType
        registry.register(NodeType.ACTION, VFBackendCallNode)
    except Exception:
        pass
