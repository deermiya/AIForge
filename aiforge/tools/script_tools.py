"""Core ExtendScript execution tools."""

from __future__ import annotations

import json
from typing import Any

from loguru import logger

from aiforge.bridges import EXTENDSCRIPT_JSON_STRINGIFY, TimeoutTier, get_bridge
from aiforge.decorators import debug_tool, log_tool_call
from aiforge.registry import register_tool


def register(mcp) -> list[str]:
    """Register Illustrator script execution tools."""
    registered_tools = []

    @debug_tool
    @log_tool_call
    def execute_script(
        script: str,
        timeout_tier: str = "normal",
        auto_focus: bool = True,
        allow_overwrite: bool = False,
        allow_discard_unsaved: bool = False,
    ) -> dict[str, Any]:
        """Execute ExtendScript/JavaScript code in Adobe Illustrator.

        Use this fallback tool for complex effects, custom filters, or long-tail
        operations not covered by `render_spec`.

        Args:
            script: ES3 ExtendScript source code to run in Illustrator.
            timeout_tier: 'normal' (30s) or 'heavy' (120s+).
            auto_focus: Briefly focus Illustrator when text/menu calls are detected.
            allow_overwrite: Must be True to overwrite an existing file on saveAs/exportFile.
            allow_discard_unsaved: Must be True to allow close(SaveOptions.DONOTSAVECHANGES).
        """
        try:
            tier = TimeoutTier(timeout_tier)
            result = get_bridge().run_jsx(
                script,
                tier=tier,
                auto_focus=auto_focus,
                allow_overwrite=allow_overwrite,
                allow_discard_unsaved=allow_discard_unsaved,
            )
            return {
                "success": True,
                "message": "Script executed successfully",
                "result": str(result) if result is not None else "undefined",
            }
        except Exception as exc:
            logger.error(f"Script execution failed: {exc}")
            return {"success": False, "error": str(exc)}

    @debug_tool
    @log_tool_call
    def execute_batch(
        scripts: list[str],
        timeout_tier: str = "heavy",
        auto_focus: bool = True,
        allow_overwrite: bool = False,
        allow_discard_unsaved: bool = False,
    ) -> dict[str, Any]:
        """Execute multiple ExtendScript snippets in one Illustrator round-trip.

        Every snippet runs even if an earlier snippet fails. Each individual
        result or error is returned in the results array.
        """
        if not scripts:
            return {"success": False, "error": "scripts list is empty"}

        parts = []
        for index, snippet in enumerate(scripts):
            parts.append(
                f"""
                try {{
                    var _r{index} = (function() {{ {snippet} }})();
                    _results.push({{index:{index}, success:true, result:String(_r{index})}});
                }} catch (_e{index}) {{
                    _results.push({{index:{index}, success:false, error:_e{index}.toString()}});
                }}"""
            )

        wrapper = (
            EXTENDSCRIPT_JSON_STRINGIFY
            + "(function(){var _results=[];"
            + "".join(parts)
            + "return _aiforgeStringify(_results);})();"
        )
        try:
            tier = TimeoutTier(timeout_tier)
            raw = get_bridge().run_jsx(
                wrapper,
                tier=tier,
                auto_focus=auto_focus,
                allow_overwrite=allow_overwrite,
                allow_discard_unsaved=allow_discard_unsaved,
            )
            results = json.loads(raw) if isinstance(raw, str) else raw
            successful = sum(1 for item in results if item.get("success"))
            return {
                "success": successful == len(results),
                "message": f"Executed {len(scripts)} scripts ({successful} succeeded)",
                "results": results,
            }
        except Exception as exc:
            logger.error(f"Batch execution failed: {exc}")
            return {"success": False, "error": str(exc)}

    registered_tools.append(register_tool(mcp, execute_script, "execute_script"))
    registered_tools.append(register_tool(mcp, execute_batch, "execute_batch"))
    return registered_tools
