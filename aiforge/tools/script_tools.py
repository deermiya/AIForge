"""Core ExtendScript execution tools."""

import json
from typing import Any

from loguru import logger

from aiforge.decorators import debug_tool, log_tool_call
from aiforge.illustrator_adapter import IllustratorApp
from aiforge.illustrator_adapter.utils import EXTENDSCRIPT_JSON_STRINGIFY
from aiforge.registry import register_tool


def register(mcp) -> list[str]:
    """Register Illustrator script execution tools."""
    registered_tools = []

    @debug_tool
    @log_tool_call
    def execute_script(script: str) -> dict[str, Any]:
        """Execute ExtendScript/JavaScript code in Adobe Illustrator.

        Use this primary automation tool for documents, artboards, layers,
        vector paths, text frames, placed images, exports, and other
        Illustrator operations supported by ExtendScript.
        """
        try:
            result = IllustratorApp().execute_javascript(script)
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
    def execute_batch(scripts: list[str]) -> dict[str, Any]:
        """Execute multiple ExtendScript snippets in one Illustrator COM call.

        Every snippet runs even if an earlier snippet fails. Each individual
        result or error is returned in the results array.
        """
        if not scripts:
            return {"success": False, "error": "scripts list is empty"}

        parts = []
        for index, script in enumerate(scripts):
            parts.append(
                f"""
                try {{
                    var _r{index} = (function() {{ {script} }})();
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
            raw = IllustratorApp().execute_javascript(wrapper)
            results = json.loads(raw) if isinstance(raw, str) else raw
            successful = sum(1 for result in results if result.get("success"))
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
