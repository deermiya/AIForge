"""Cross-platform Adobe Illustrator communication bridges."""

from aiforge.bridges.base import (
    EXTENDSCRIPT_JSON_STRINGIFY,
    BridgeError,
    BridgeTimeoutError,
    GuardrailError,
    IllustratorBridge,
    TimeoutTier,
    check_script_guardrails,
    guard_output_path,
    js_escape_string,
    needs_foreground_focus,
    resolve_timeout,
)
from aiforge.bridges.factory import create_bridge, get_bridge, reset_bridge, set_bridge
from aiforge.bridges.macos import MacOSAScriptBridge
from aiforge.bridges.windows import WinCOMBridge

__all__ = [
    "EXTENDSCRIPT_JSON_STRINGIFY",
    "BridgeError",
    "BridgeTimeoutError",
    "GuardrailError",
    "IllustratorBridge",
    "MacOSAScriptBridge",
    "TimeoutTier",
    "WinCOMBridge",
    "check_script_guardrails",
    "create_bridge",
    "get_bridge",
    "guard_output_path",
    "js_escape_string",
    "needs_foreground_focus",
    "reset_bridge",
    "resolve_timeout",
    "set_bridge",
]
