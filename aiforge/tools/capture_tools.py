"""PNG preview export for AI visual feedback."""

import base64
import json
import os
import tempfile
from typing import Any

from loguru import logger

from aiforge.decorators import debug_tool, log_tool_call
from aiforge.illustrator_adapter import IllustratorApp
from aiforge.illustrator_adapter.utils import EXTENDSCRIPT_JSON_STRINGIFY, js_escape_string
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
        if not IllustratorApp().has_active_document():
            return {"success": False, "error": "No active document"}

        temp_stem = os.path.join(tempfile.gettempdir(), "aiforge_capture")
        temp_path = f"{temp_stem}.png"
        escaped_stem = js_escape_string(temp_stem)
        script = EXTENDSCRIPT_JSON_STRINGIFY + f"""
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
            raw = IllustratorApp().execute_javascript(script)
            dimensions = json.loads(raw) if isinstance(raw, str) else raw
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
