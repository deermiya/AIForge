"""Bridge singleton factory for Windows and macOS."""

from __future__ import annotations

import os
import sys

from aiforge.bridges.base import BridgeError, IllustratorBridge
from aiforge.bridges.macos import MacOSAScriptBridge
from aiforge.bridges.windows import WinCOMBridge

_bridge_instance: IllustratorBridge | None = None


def create_bridge(platform_override: str | None = None) -> IllustratorBridge:
    """Create a fresh platform-appropriate IllustratorBridge instance."""
    target = (platform_override or os.environ.get("AIFORGE_BRIDGE") or sys.platform).lower()
    if target in ("win32", "windows", "win", "com"):
        return WinCOMBridge()
    if target in ("darwin", "macos", "mac", "osascript"):
        return MacOSAScriptBridge()
    raise BridgeError(
        f"Unsupported platform '{target}'. AIForge supports Windows (COM) and macOS (osascript)."
    )


def get_bridge() -> IllustratorBridge:
    """Return the process-wide IllustratorBridge singleton."""
    global _bridge_instance
    if _bridge_instance is None:
        _bridge_instance = create_bridge()
    return _bridge_instance


def set_bridge(bridge: IllustratorBridge | None) -> None:
    """Override the process-wide bridge singleton (useful for testing or custom transports)."""
    global _bridge_instance
    _bridge_instance = bridge


def reset_bridge() -> None:
    """Clear the cached bridge singleton."""
    set_bridge(None)
