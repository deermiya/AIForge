"""Backward-compatible wrapper around `aiforge.bridges` (deprecated in v0.3.0)."""

from __future__ import annotations

from typing import Any

from aiforge.bridges import TimeoutTier, get_bridge


class IllustratorApp:
    """Compatibility facade delegating to the v0.3.0 IllustratorBridge singleton."""

    _instance = None
    _app = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def execute_javascript(self, script: str) -> Any:
        return get_bridge().run_jsx(script, tier=TimeoutTier.NORMAL)

    def has_active_document(self) -> bool:
        return get_bridge().has_active_document()

    def get_illustrator_version(self) -> str:
        return get_bridge().get_version()
