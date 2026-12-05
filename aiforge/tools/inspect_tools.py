"""Read-only Illustrator inspection and object verification tools."""

from __future__ import annotations

import json
from typing import Any

from loguru import logger

from aiforge.bridges import TimeoutTier, get_bridge
from aiforge.decorators import debug_tool, log_tool_call
from aiforge.registry import register_tool


def register(mcp) -> list[str]:
    """Register Illustrator inspection tools (get_session_info, get_document_structure, inspect_objects)."""
    registered_tools = []

    @debug_tool
    @log_tool_call
    def get_session_info() -> dict[str, Any]:
        """Get Illustrator connection status, platform bridge, version, and document overview."""
        bridge = get_bridge()
        try:
            context = bridge.run_jsx_json(
                """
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
                """,
                tier=TimeoutTier.NORMAL,
                auto_focus=False,
            )
            return {
                "success": True,
                "platform": bridge.platform_name,
                "illustrator_running": True,
                "illustrator_version": bridge.get_version(),
                **context,
            }
        except Exception as exc:
            logger.error(f"Failed to get Illustrator session info: {exc}")
            return {
                "success": False,
                "platform": bridge.platform_name,
                "illustrator_running": False,
                "error": str(exc),
            }

    @debug_tool
    @log_tool_call
    def get_document_structure() -> dict[str, Any]:
        """Get layers and artboards from the active Illustrator document."""
        bridge = get_bridge()
        if not bridge.has_active_document():
            return {"success": False, "error": "No active document"}

        try:
            structure = bridge.run_jsx_json(
                """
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
                """,
                tier=TimeoutTier.NORMAL,
                auto_focus=False,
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

    @debug_tool
    @log_tool_call
    def inspect_objects(names: list[str] | None = None, limit: int = 100) -> dict[str, Any]:
        """Inspect named PageItems in the active document for structural verification.

        Reads back actual `geometricBounds`, top-left normalized `[x, y, width, height]`,
        fill/stroke colors, opacity, and native text properties (font, size, contents).
        Pair with `capture_preview` for structure + vision closed-loop refinement.

        Args:
            names: Optional list of exact `item.name` identifiers to inspect.
                When omitted, inspects up to `limit` named items in the document.
            limit: Maximum items returned when `names` is omitted (default 100).
        """
        bridge = get_bridge()
        if not bridge.has_active_document():
            return {"success": False, "error": "No active document"}
        if limit <= 0:
            return {"success": False, "error": "limit must be greater than zero"}

        names_json = json.dumps(names if names is not None else [], ensure_ascii=False)
        filter_by_names = "true" if names is not None else "false"
        script = f"""
        (function() {{
            var doc = app.activeDocument;
            var abIndex = doc.artboards.getActiveArtboardIndex();
            var abRect = doc.artboards[abIndex].artboardRect;
            var abLeft = abRect[0];
            var abTop = abRect[1];
            var targetNames = {names_json};
            var filterMode = {filter_by_names};
            var maxItems = {int(limit)};

            function _inTargets(name) {{
                for (var i = 0; i < targetNames.length; i++) {{
                    if (targetNames[i] === name) return true;
                }}
                return false;
            }}

            function _toHex2(n) {{
                var v = Math.max(0, Math.min(255, Math.round(n)));
                var h = v.toString(16).toUpperCase();
                return h.length === 1 ? "0" + h : h;
            }}

            function _colorToStr(col) {{
                if (!col) return null;
                if (col.typename === "RGBColor") {{
                    return "#" + _toHex2(col.red) + _toHex2(col.green) + _toHex2(col.blue);
                }}
                if (col.typename === "CMYKColor") {{
                    return "cmyk(" + Math.round(col.cyan) + "," + Math.round(col.magenta) + "," + Math.round(col.yellow) + "," + Math.round(col.black) + ")";
                }}
                if (col.typename === "GradientColor") {{
                    return "gradient:" + (col.gradient ? col.gradient.name : "unnamed");
                }}
                if (col.typename === "GrayColor") {{
                    return "gray(" + Math.round(col.gray) + ")";
                }}
                return col.typename;
            }}

            var found = [];
            var foundMap = {{}};

            for (var i = 0; i < doc.pageItems.length; i++) {{
                var item = doc.pageItems[i];
                var itemName = item.name || "";
                if (filterMode) {{
                    if (!_inTargets(itemName)) continue;
                }} else {{
                    if (!itemName) continue;
                    if (found.length >= maxItems) break;
                }}

                var gb = item.geometricBounds;
                var normBounds = [
                    Math.round((gb[0] - abLeft) * 100) / 100,
                    Math.round((abTop - gb[1]) * 100) / 100,
                    Math.round(Math.abs(gb[2] - gb[0]) * 100) / 100,
                    Math.round(Math.abs(gb[1] - gb[3]) * 100) / 100
                ];

                var entry = {{
                    name: itemName,
                    typename: item.typename,
                    layer: item.layer ? item.layer.name : null,
                    hidden: Boolean(item.hidden),
                    locked: Boolean(item.locked),
                    opacity: typeof item.opacity === "number" ? item.opacity : 100,
                    geometric_bounds: [gb[0], gb[1], gb[2], gb[3]],
                    bounds: normBounds
                }};

                if (item.typename === "PathItem") {{
                    entry.filled = Boolean(item.filled);
                    entry.fill_color = item.filled ? _colorToStr(item.fillColor) : "none";
                    entry.stroked = Boolean(item.stroked);
                    entry.stroke_color = item.stroked ? _colorToStr(item.strokeColor) : "none";
                    entry.stroke_width = item.stroked ? item.strokeWidth : 0;
                }} else if (item.typename === "TextFrame") {{
                    entry.contents = item.contents;
                    try {{
                        var ca = item.textRange.characterAttributes;
                        entry.font = ca.textFont ? ca.textFont.name : null;
                        entry.font_size = ca.size;
                        entry.fill_color = _colorToStr(ca.fillColor);
                    }} catch (_te) {{
                        entry.text_error = String(_te);
                    }}
                }} else if (item.typename === "GroupItem") {{
                    entry.child_count = item.pageItems.length;
                }}

                found.push(entry);
                foundMap[itemName] = true;
            }}

            var missing = [];
            if (filterMode) {{
                for (var m = 0; m < targetNames.length; m++) {{
                    if (!foundMap[targetNames[m]]) missing.push(targetNames[m]);
                }}
            }}

            return _aiforgeStringify({{
                artboard_index: abIndex,
                matched_count: found.length,
                objects: found,
                missing: missing
            }});
        }})();
        """

        try:
            data = bridge.run_jsx_json(script, tier=TimeoutTier.NORMAL, auto_focus=False)
            return {"success": True, **data}
        except Exception as exc:
            logger.error(f"Failed to inspect objects: {exc}")
            return {"success": False, "error": str(exc)}

    registered_tools.append(register_tool(mcp, get_session_info, "get_session_info"))
    registered_tools.append(register_tool(mcp, get_document_structure, "get_document_structure"))
    registered_tools.append(register_tool(mcp, inspect_objects, "inspect_objects"))
    return registered_tools
