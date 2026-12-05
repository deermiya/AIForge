"""Cross-platform Adobe Illustrator bridge interface, timeouts, and safety guardrails."""

from __future__ import annotations

import abc
import json
import os
import re
from enum import Enum
from pathlib import Path
from typing import Any

# ES3-compatible JSON serializer injected into ExtendScript payloads.
EXTENDSCRIPT_JSON_STRINGIFY = r"""
function _aiforgeStringify(value) {
    if (value === null) return "null";
    var type = typeof value;
    if (type === "string") {
        return '"' + value.replace(/\\/g, "\\\\")
            .replace(/"/g, '\\"')
            .replace(/\r/g, "\\r")
            .replace(/\n/g, "\\n")
            .replace(/\t/g, "\\t") + '"';
    }
    if (type === "number") {
        return (isNaN(value) || !isFinite(value)) ? "null" : String(value);
    }
    if (type === "boolean") return String(value);
    if (value instanceof Array) {
        var items = [];
        for (var i = 0; i < value.length; i++) {
            items.push(_aiforgeStringify(value[i]));
        }
        return "[" + items.join(",") + "]";
    }
    if (type === "object") {
        var properties = [];
        for (var key in value) {
            if (value.hasOwnProperty(key) && typeof value[key] !== "undefined") {
                properties.push(_aiforgeStringify(key) + ":" + _aiforgeStringify(value[key]));
            }
        }
        return "{" + properties.join(",") + "}";
    }
    return "null";
}
"""


class BridgeError(RuntimeError):
    """Base error for Illustrator bridge failures."""


class BridgeTimeoutError(BridgeError, TimeoutError):
    """Raised when an ExtendScript execution exceeds its configured timeout."""


class GuardrailError(BridgeError):
    """Raised when a destructive or unsafe operation is blocked by guardrails."""


class TimeoutTier(str, Enum):
    """Tiered timeout levels for Illustrator operations."""

    NORMAL = "normal"
    HEAVY = "heavy"


DEFAULT_TIMEOUT_NORMAL_SEC = 30.0
DEFAULT_TIMEOUT_HEAVY_SEC = 120.0
MAX_TIMEOUT_SEC = 1800.0


def resolve_timeout(tier: TimeoutTier | str = TimeoutTier.NORMAL, explicit: float | None = None) -> float:
    """Resolve effective timeout in seconds from explicit override, env vars, or tier defaults."""
    if explicit is not None:
        if explicit <= 0 or explicit > MAX_TIMEOUT_SEC:
            raise ValueError(f"timeout must be in (0, {MAX_TIMEOUT_SEC}], got {explicit}")
        return float(explicit)

    normalized = TimeoutTier(tier) if isinstance(tier, str) else tier
    env_key = "AIFORGE_TIMEOUT_HEAVY" if normalized is TimeoutTier.HEAVY else "AIFORGE_TIMEOUT_NORMAL"
    default_val = DEFAULT_TIMEOUT_HEAVY_SEC if normalized is TimeoutTier.HEAVY else DEFAULT_TIMEOUT_NORMAL_SEC

    raw = os.environ.get(env_key)
    if raw is not None:
        try:
            parsed = float(raw.strip())
            if 0 < parsed <= MAX_TIMEOUT_SEC:
                return parsed
        except ValueError:
            pass
    return default_val


def js_escape_string(text: str) -> str:
    """Escape a Python string for safe embedding inside a double-quoted ExtendScript string."""
    return (
        text.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )


# Patterns that trigger brief foreground activation to avoid Illustrator's background stall bug
# (text frame creation and menu commands can stall for minutes when Illustrator is unfocused).
_FOREGROUND_PATTERNS = re.compile(
    r"\b(?:textFrames|areaText|pointText|pathText|textRange|executeMenuCommand)\b"
)

# Destructive close pattern: doc.close(SaveOptions.DONOTSAVECHANGES)
_DISCARD_CLOSE_PATTERN = re.compile(
    r"\.close\s*\(\s*SaveOptions\.DONOTSAVECHANGES\s*\)"
)

# Direct saveAs / exportFile calls with a literal path string for static overwrite detection.
_LITERAL_OUTPUT_PATH_PATTERN = re.compile(
    r"(?:saveAs|exportFile)\s*\(\s*new\s+File\s*\(\s*['\"]([^'\"]+)['\"]\s*\)"
)


def needs_foreground_focus(script: str) -> bool:
    """Return True if the ExtendScript performs text or menu operations that stall in background."""
    return bool(_FOREGROUND_PATTERNS.search(script))


def guard_output_path(path: str | Path, *, overwrite: bool = False) -> Path:
    """Validate that writing to *path* will not silently overwrite an existing file."""
    target = Path(path).expanduser()
    if not overwrite and target.exists():
        raise GuardrailError(
            f"Refusing to overwrite existing file '{target}'. Pass overwrite=True to replace it."
        )
    return target


def check_script_guardrails(
    script: str,
    *,
    allow_overwrite: bool = False,
    allow_discard_unsaved: bool = False,
) -> None:
    """Block destructive close/overwrite operations unless explicitly opted in."""
    if not allow_discard_unsaved and _DISCARD_CLOSE_PATTERN.search(script):
        raise GuardrailError(
            "Blocked doc.close(SaveOptions.DONOTSAVECHANGES) to protect unsaved work. "
            "Pass allow_discard_unsaved=True if discarding changes is intentional."
        )

    if not allow_overwrite:
        for match in _LITERAL_OUTPUT_PATH_PATTERN.finditer(script):
            raw_path = match.group(1).replace("\\\\", "\\")
            candidate = Path(raw_path)
            if candidate.exists():
                raise GuardrailError(
                    f"Blocked saveAs/exportFile targeting existing file '{candidate}'. "
                    "Pass allow_overwrite=True to overwrite."
                )


class IllustratorBridge(abc.ABC):
    """Unified cross-platform communication interface for Adobe Illustrator."""

    platform_name: str = "unknown"

    @abc.abstractmethod
    def run_jsx(
        self,
        script: str,
        *,
        timeout: float | None = None,
        tier: TimeoutTier | str = TimeoutTier.NORMAL,
        auto_focus: bool = True,
        allow_overwrite: bool = False,
        allow_discard_unsaved: bool = False,
    ) -> Any:
        """Execute ExtendScript in Adobe Illustrator and return its result."""

    @abc.abstractmethod
    def focus_window(self) -> bool:
        """Bring Adobe Illustrator to the foreground. Returns True if activated."""

    @abc.abstractmethod
    def get_version(self) -> str:
        """Return the Adobe Illustrator version string."""

    @abc.abstractmethod
    def is_running(self) -> bool:
        """Return True if Adobe Illustrator is reachable."""

    def has_active_document(self) -> bool:
        """Return True if Illustrator currently has at least one open document."""
        try:
            raw = self.run_jsx(
                "(function(){ return app.documents.length > 0 ? 'true' : 'false'; })();",
                tier=TimeoutTier.NORMAL,
                auto_focus=False,
            )
            return str(raw).strip().lower() == "true"
        except Exception:
            return False

    def run_jsx_json(
        self,
        script: str,
        *,
        timeout: float | None = None,
        tier: TimeoutTier | str = TimeoutTier.NORMAL,
        auto_focus: bool = True,
        allow_overwrite: bool = False,
        allow_discard_unsaved: bool = False,
    ) -> Any:
        """Execute ExtendScript that returns a JSON string (with ES3 stringify injected)."""
        payload = EXTENDSCRIPT_JSON_STRINGIFY + "\n" + script
        raw = self.run_jsx(
            payload,
            timeout=timeout,
            tier=tier,
            auto_focus=auto_focus,
            allow_overwrite=allow_overwrite,
            allow_discard_unsaved=allow_discard_unsaved,
        )
        if isinstance(raw, dict | list):
            return raw
        if raw is None or str(raw).strip() == "":
            return None
        return json.loads(str(raw))
