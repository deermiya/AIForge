"""Editable SVG import tool (`import_svg_as_editable`)."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Any

from loguru import logger

from aiforge.bridges import TimeoutTier, get_bridge, js_escape_string
from aiforge.decorators import debug_tool, log_tool_call
from aiforge.registry import register_tool


def register(mcp) -> list[str]:
    """Register the `import_svg_as_editable` MCP tool."""
    registered_tools = []

    @debug_tool
    @log_tool_call
    def import_svg_as_editable(
        svg_path: str | None = None,
        svg_content: str | None = None,
        target_layer: str | None = None,
        x: float = 0.0,
        y: float = 0.0,
        width: float | None = None,
        height: float | None = None,
        name_prefix: str = "svg_import",
        ungroup: bool = True,
    ) -> dict[str, Any]:
        """Import an SVG file or raw SVG markup into the active Illustrator document as native editable paths.

        Opens the SVG in a temporary document, duplicates its vector artwork into the target
        artboard (top-left coordinates), closes the temporary SVG document cleanly, and
        optionally ungroups it into editable native paths with unique `item.name` tags.

        Args:
            svg_path: Local path to an `.svg` file. Mutually exclusive with `svg_content`.
            svg_content: Raw `<svg>...</svg>` XML string to write to a temp file and import.
            target_layer: Destination layer name (created if missing; defaults to active layer).
            x: Top-left X offset on the active artboard.
            y: Top-left Y offset on the active artboard.
            width: Optional target width (scales proportionally if `height` is omitted).
            height: Optional target height (scales proportionally if `width` is omitted).
            name_prefix: Prefix for unique `item.name` tags assigned to imported items.
            ungroup: If True, recursively ungroups imported wrapper groups into native paths.
        """
        if not svg_path and not svg_content:
            return {"success": False, "error": "Either svg_path or svg_content must be provided"}
        if width is not None and width <= 0:
            return {"success": False, "error": "width must be greater than zero"}
        if height is not None and height <= 0:
            return {"success": False, "error": "height must be greater than zero"}

        bridge = get_bridge()
        if not bridge.has_active_document():
            return {"success": False, "error": "No active document"}

        temp_svg: str | None = None
        if svg_content is not None:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                suffix=".svg",
                prefix="aiforge_import_",
                delete=False,
            ) as tmp:
                tmp.write(svg_content)
                temp_svg = tmp.name
            resolved_path = Path(temp_svg)
        else:
            resolved_path = Path(svg_path or "").expanduser().resolve()
            if not resolved_path.is_file():
                return {"success": False, "error": f"SVG file not found: {resolved_path}"}

        escaped_svg = js_escape_string(str(resolved_path))
        escaped_layer = js_escape_string(target_layer) if target_layer else ""
        escaped_prefix = js_escape_string(name_prefix)
        width_js = "null" if width is None else str(float(width))
        height_js = "null" if height is None else str(float(height))
        ungroup_js = "true" if ungroup else "false"

        script = f"""
        (function() {{
            var targetDoc = app.activeDocument;
            var abIndex = targetDoc.artboards.getActiveArtboardIndex();
            var abRect = targetDoc.artboards[abIndex].artboardRect;
            var abLeft = abRect[0];
            var abTop = abRect[1];

            var destLayer = targetDoc.activeLayer;
            var reqLayer = "{escaped_layer}";
            if (reqLayer !== "") {{
                var matched = null;
                for (var li = 0; li < targetDoc.layers.length; li++) {{
                    if (targetDoc.layers[li].name === reqLayer) {{
                        matched = targetDoc.layers[li];
                        break;
                    }}
                }}
                if (!matched) {{
                    matched = targetDoc.layers.add();
                    matched.name = reqLayer;
                }}
                matched.locked = false;
                destLayer = matched;
            }}

            var svgFile = new File("{escaped_svg}");
            var svgDoc = app.open(svgFile);
            var wrapper = destLayer.groupItems.add();
            wrapper.name = "{escaped_prefix}_root";

            try {{
                for (var i = svgDoc.pageItems.length - 1; i >= 0; i--) {{
                    var srcItem = svgDoc.pageItems[i];
                    if (srcItem.parent && srcItem.parent.typename === "Layer") {{
                        srcItem.duplicate(wrapper, ElementPlacement.PLACEATBEGINNING);
                    }}
                }}
            }} finally {{
                svgDoc.close(SaveOptions.DONOTSAVECHANGES);
            }}

            targetDoc.activate();

            // Optional scaling while grouped so relative geometry stays intact
            var reqW = {width_js};
            var reqH = {height_js};
            if (wrapper.width > 0 && wrapper.height > 0 && (reqW !== null || reqH !== null)) {{
                var scaleX = reqW !== null ? (reqW / wrapper.width) * 100 : (reqH / wrapper.height) * 100;
                var scaleY = reqH !== null ? (reqH / wrapper.height) * 100 : scaleX;
                wrapper.resize(scaleX, scaleY, true, true, true, true, scaleX, Transformation.TOPLEFT);
            }}

            wrapper.left = abLeft + {float(x)};
            wrapper.top = abTop - {float(y)};

            var importedNames = [];
            var counter = 0;

            function _flattenGroup(grp, dest) {{
                var children = [];
                for (var c = 0; c < grp.pageItems.length; c++) {{
                    children.push(grp.pageItems[c]);
                }}
                for (var k = 0; k < children.length; k++) {{
                    var ch = children[k];
                    if (ch.typename === "GroupItem") {{
                        _flattenGroup(ch, dest);
                    }} else {{
                        ch.move(dest, ElementPlacement.PLACEATEND);
                        counter++;
                        ch.name = "{escaped_prefix}_" + counter;
                        importedNames.push(ch.name);
                    }}
                }}
                grp.remove();
            }}

            if ({ungroup_js}) {{
                _flattenGroup(wrapper, destLayer);
            }} else {{
                importedNames.push(wrapper.name);
            }}

            app.redraw();
            return _aiforgeStringify({{
                imported_count: importedNames.length,
                layer: destLayer.name,
                object_names: importedNames
            }});
        }})();
        """

        try:
            # allow_discard_unsaved=True applies strictly to closing the ephemeral opened SVG doc
            result = bridge.run_jsx_json(
                script,
                tier=TimeoutTier.HEAVY,
                auto_focus=False,
                allow_discard_unsaved=True,
            )
            return {
                "success": True,
                "message": f"Imported {result['imported_count']} editable SVG item(s) into '{result['layer']}'",
                **result,
            }
        except Exception as exc:
            logger.error(f"import_svg_as_editable failed: {exc}")
            return {"success": False, "error": str(exc)}
        finally:
            if temp_svg and os.path.exists(temp_svg):
                try:
                    os.remove(temp_svg)
                except OSError:
                    pass

    registered_tools.append(register_tool(mcp, import_svg_as_editable, "import_svg_as_editable"))
    return registered_tools
