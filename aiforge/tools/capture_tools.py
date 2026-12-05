"""PNG preview export for AI visual feedback."""

from __future__ import annotations

import base64
import os
import tempfile
import uuid
from typing import Any

from loguru import logger

from aiforge.bridges import TimeoutTier, get_bridge, js_escape_string
from aiforge.decorators import debug_tool, log_tool_call
from aiforge.registry import register_tool


def register(mcp) -> list[str]:
    """Register Illustrator preview capture tool."""
    registered_tools = []

    @debug_tool
    @log_tool_call
    def capture_preview(max_width: int = 1920) -> dict[str, Any]:
        """Export the active Illustrator artboard to a temporary PNG.

        Args:
            max_width: Maximum PNG width in pixels. Larger artboards are
                scaled proportionally. Use a positive integer.
        """
        if max_width <= 0:
            return {"success": False, "error": "max_width must be greater than zero"}
        bridge = get_bridge()
        if not bridge.has_active_document():
            return {"success": False, "error": "No active document"}

        temp_stem = os.path.join(tempfile.gettempdir(), f"aiforge_capture_{uuid.uuid4().hex[:8]}")
        temp_path = f"{temp_stem}.png"
        escaped_stem = js_escape_string(temp_stem)
        script = f"""
        (function() {{
            var doc = app.activeDocument;
            var index = doc.artboards.getActiveArtboardIndex();
            var rect = doc.artboards[index].artboardRect;
            var width = Math.abs(rect[2] - rect[0]);
            var height = Math.abs(rect[1] - rect[3]);
            var scale = width > {max_width} ? ({max_width} / width) * 100 : 100;
            var options = new ExportOptionsPNG24();
            options.antiAliasing = true;
            options.artBoardClipping = true;
            options.horizontalScale = scale;
            options.verticalScale = scale;
            options.transparency = true;
            doc.exportFile(new File("{escaped_stem}"), ExportType.PNG24, options);
            return _aiforgeStringify({{
                width: Math.round(width * scale / 100),
                height: Math.round(height * scale / 100),
                artboard_index: index
            }});
        }})();
        """

        try:
            dimensions = bridge.run_jsx_json(
                script,
                tier=TimeoutTier.HEAVY,
                auto_focus=False,
                allow_overwrite=True,  # unique temp file
            )
            with open(temp_path, "rb") as image_file:
                encoded = base64.b64encode(image_file.read()).decode("utf-8")
            return {
                "success": True,
                "message": f"Preview captured ({dimensions['width']}x{dimensions['height']}px)",
                "image_base64": encoded,
                "format": "png",
                **dimensions,
            }
        except Exception as exc:
            logger.error(f"Failed to capture Illustrator preview: {exc}")
            return {"success": False, "error": str(exc)}
        finally:
            try:
                os.remove(temp_path)
            except OSError:
                pass

    registered_tools.append(register_tool(mcp, capture_preview, "capture_preview"))
    return registered_tools
