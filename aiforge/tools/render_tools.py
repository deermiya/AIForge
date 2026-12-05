"""Structured JSON spec rendering tool (`render_spec`)."""

from __future__ import annotations

import json
from typing import Any

from loguru import logger
from pydantic import ValidationError

from aiforge.bridges import TimeoutTier, get_bridge
from aiforge.decorators import debug_tool, log_tool_call
from aiforge.registry import register_tool
from aiforge.spec import DesignSpec, compile_render_jsx


def register(mcp) -> list[str]:
    """Register the structured `render_spec` MCP tool."""
    registered_tools = []

    @debug_tool
    @log_tool_call
    def render_spec(
        spec: dict[str, Any] | str,
        create_document: bool = True,
        artboard_index: int = 0,
    ) -> dict[str, Any]:
        """Validate a structured DesignSpec JSON and render it in Illustrator via ES3 JSX.

        Automatically normalizes top-left canvas coordinates to Illustrator's inverted Y-axis,
        assigns a unique `item.name` to every created object, and returns the object registry
        for follow-up `inspect_objects` verification.

        Args:
            spec: Structured DesignSpec dictionary or JSON string (matching `ai-image-analyzer`).
            create_document: If True, creates a new Illustrator document from `spec.document`.
                If False, renders onto the active document's `artboard_index`.
            artboard_index: Target artboard index when `create_document=False`.
        """
        try:
            raw_data = json.loads(spec) if isinstance(spec, str) else spec
            design_spec = DesignSpec.model_validate(raw_data)
        except (json.JSONDecodeError, ValidationError) as exc:
            logger.error(f"Spec validation failed: {exc}")
            return {"success": False, "error": f"Invalid DesignSpec: {exc}"}

        script, registry = compile_render_jsx(
            design_spec,
            create_document=create_document,
            artboard_index=artboard_index,
        )

        bridge = get_bridge()
        try:
            report = bridge.run_jsx_json(
                script,
                tier=TimeoutTier.HEAVY,
                auto_focus=design_spec.contains_text(),
            )
            return {
                "success": True,
                "message": f"Rendered {report['rendered_count']} items",
                "rendered_count": report["rendered_count"],
                "object_names": [entry["name"] for entry in registry],
                "registry": registry,
                "warnings": report.get("warnings", []),
                "artboard": report.get("artboard"),
            }
        except Exception as exc:
            logger.error(f"render_spec failed: {exc}")
            return {"success": False, "error": str(exc)}

    registered_tools.append(register_tool(mcp, render_spec, "render_spec"))
    return registered_tools
