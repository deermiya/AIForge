"""Read-only Illustrator inspection tools."""

import json
from typing import Any

from loguru import logger

from aiforge.decorators import debug_tool, log_tool_call
from aiforge.illustrator_adapter import IllustratorApp
from aiforge.illustrator_adapter.utils import EXTENDSCRIPT_JSON_STRINGIFY
from aiforge.registry import register_tool


def _run_json(script: str) -> dict[str, Any]:
    """Execute a script that returns serialized JSON."""
    raw = IllustratorApp().execute_javascript(script)
    return json.loads(raw) if isinstance(raw, str) else raw


def register(mcp) -> list[str]:
    """Register Illustrator inspection tools."""
    registered_tools = []

    @debug_tool
    @log_tool_call
    def get_session_info() -> dict[str, Any]:
        """Get Illustrator connection status, version, and document overview."""
        illustrator = IllustratorApp()
        try:
            context = _run_json(
                EXTENDSCRIPT_JSON_STRINGIFY
                + """
                (function() {
                    var result = {has_document:false, document:null};
                    if (app.documents.length === 0) return _aiforgeStringify(result);
                    var doc = app.activeDocument;
                    result.has_document = true;
                    result.document = {
                        name: doc.name,
                        path: doc.saved ? doc.fullName.fsName : null,
                        saved: doc.saved,
                        layer_count: doc.layers.length,
                        artboard_count: doc.artboards.length,
                        page_item_count: doc.pageItems.length,
                        active_artboard_index: doc.artboards.getActiveArtboardIndex()
                    };
                    return _aiforgeStringify(result);
                })();
                """
            )
            return {
                "success": True,
                "illustrator_running": True,
                "illustrator_version": illustrator.get_illustrator_version(),
                **context,
            }
        except Exception as exc:
            logger.error(f"Failed to get Illustrator session info: {exc}")
            return {"success": False, "illustrator_running": False, "error": str(exc)}

    @debug_tool
    @log_tool_call
    def get_document_structure() -> dict[str, Any]:
        """Get layers and artboards from the active Illustrator document."""
        if not IllustratorApp().has_active_document():
            return {"success": False, "error": "No active document"}

        try:
            structure = _run_json(
                EXTENDSCRIPT_JSON_STRINGIFY
                + """
                (function() {
                    var doc = app.activeDocument;
                    var layers = [];
                    var artboards = [];
                    for (var i = 0; i < doc.layers.length; i++) {
                        var layer = doc.layers[i];
                        layers.push({
                            index: i,
                            name: layer.name,
                            visible: layer.visible,
                            locked: layer.locked,
                            printable: layer.printable,
                            page_item_count: layer.pageItems.length
                        });
                    }
                    for (var j = 0; j < doc.artboards.length; j++) {
                        var artboard = doc.artboards[j];
                        var rect = artboard.artboardRect;
                        artboards.push({
                            index: j,
                            name: artboard.name,
                            active: j === doc.artboards.getActiveArtboardIndex(),
                            bounds: {left:rect[0], top:rect[1], right:rect[2], bottom:rect[3]},
                            width: Math.abs(rect[2] - rect[0]),
                            height: Math.abs(rect[1] - rect[3])
                        });
                    }
                    return _aiforgeStringify({layers:layers, artboards:artboards});
                })();
                """
            )
            return {
                "success": True,
                "total_layers": len(structure["layers"]),
                "total_artboards": len(structure["artboards"]),
                **structure,
            }
        except Exception as exc:
            logger.error(f"Failed to inspect Illustrator document: {exc}")
            return {"success": False, "error": str(exc)}

    registered_tools.append(register_tool(mcp, get_session_info, "get_session_info"))
    registered_tools.append(register_tool(mcp, get_document_structure, "get_document_structure"))
    return registered_tools
