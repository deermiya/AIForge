"""macOS AppleScript (osascript) bridge for Adobe Illustrator."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
import threading
from typing import Any

from loguru import logger

from aiforge.bridges.base import (
    BridgeError,
    BridgeTimeoutError,
    IllustratorBridge,
    TimeoutTier,
    check_script_guardrails,
    needs_foreground_focus,
    resolve_timeout,
)


def _has_osascript_error_code(stderr: str, code: int) -> bool:
    """Match trailing AppleScript error codes like '(-1712)' without false positives on temp UUIDs."""
    return bool(re.search(rf"\(-{code}\)", stderr))


def _format_osascript_error(stderr: str, timeout: float) -> str:
    """Translate raw osascript diagnostics into actionable error messages."""
    if "Connection is invalid" in stderr or "Application isn’t running" in stderr:
        return "Adobe Illustrator is not running. Please launch Illustrator and retry."
    if "not allowed to send keystrokes" in stderr or "not allowed assistive access" in stderr or "(-1743)" in stderr:
        return (
            "macOS Automation permission denied. Enable access in "
            "System Settings -> Privacy & Security -> Automation."
        )
    if _has_osascript_error_code(stderr, 1712):
        return (
            f"Illustrator AppleEvent timed out ({timeout:.0f}s). Text operations can stall when "
            "Illustrator is unfocused; check document state before retrying or raise "
            f"AIFORGE_TIMEOUT_HEAVY. Raw: {stderr.strip()}"
        )
    if _has_osascript_error_code(stderr, 2741):
        return (
            "Could not read Illustrator scripting terminology (-2741). "
            f"Verify AIFORGE_ILLUSTRATOR_APP or wait for Illustrator to settle. Raw: {stderr.strip()}"
        )
    return stderr.strip() or "Unknown osascript failure"


class MacOSAScriptBridge(IllustratorBridge):
    """Illustrator bridge backed by macOS osascript / AppleScript."""

    platform_name = "macos"

    def __init__(self, app_name: str | None = None) -> None:
        self._app_name = app_name or os.environ.get("AIFORGE_ILLUSTRATOR_APP", "Adobe Illustrator")
        self._lock = threading.Lock()
        self._version_cache: str | None = None

    def _run_osascript(self, lines: list[str], timeout: float) -> str:
        cmd: list[str] = ["osascript"]
        for line in lines:
            cmd.extend(["-e", line])

        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise BridgeTimeoutError(
                f"osascript timed out after {timeout:.1f}s. Illustrator may still be busy — "
                "inspect document state before retrying."
            ) from exc

        if proc.returncode != 0:
            stderr = proc.stderr or ""
            if _has_osascript_error_code(stderr, 1712):
                raise BridgeTimeoutError(_format_osascript_error(stderr, timeout))
            raise BridgeError(_format_osascript_error(stderr, timeout))

        return proc.stdout.strip()

    def focus_window(self) -> bool:
        try:
            self._run_osascript([f'tell application "{self._app_name}" to activate'], timeout=10.0)
            return True
        except Exception as exc:
            logger.warning(f"Failed to activate {self._app_name} on macOS: {exc}")
            return False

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
        if not script or not script.strip():
            raise ValueError("Script cannot be empty")

        check_script_guardrails(
            script,
            allow_overwrite=allow_overwrite,
            allow_discard_unsaved=allow_discard_unsaved,
        )

        effective_timeout = resolve_timeout(tier, timeout)
        should_focus = auto_focus and needs_foreground_focus(script)
        apple_timeout = max(int(effective_timeout), 1)

        tmp_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                suffix=".jsx",
                prefix="aiforge_",
                delete=False,
            ) as tmp:
                tmp.write(script)
                tmp_path = tmp.name

            escaped_path = tmp_path.replace("\\", "\\\\").replace('"', '\\"')
            lines = [
                f"with timeout of {apple_timeout} seconds",
                f'    tell application "{self._app_name}"',
            ]
            if should_focus:
                logger.debug("Text/menu operation detected; activating Illustrator on macOS")
                lines.append("        activate")
            lines.extend(
                [
                    f'        do javascript (read POSIX file "{escaped_path}" as «class utf8»)',
                    "    end tell",
                    "end timeout",
                ]
            )

            with self._lock:
                return self._run_osascript(lines, timeout=effective_timeout + 5.0)
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    def get_version(self) -> str:
        if self._version_cache:
            return self._version_cache
        try:
            ver = self._run_osascript([f'tell application "{self._app_name}" to get version'], timeout=10.0)
            self._version_cache = ver or "Unknown"
            return self._version_cache
        except Exception:
            return "Unknown"

    def is_running(self) -> bool:
        try:
            out = self._run_osascript(
                [f'tell application "System Events" to (name of processes) contains "{self._app_name}"'],
                timeout=10.0,
            )
            if out.lower() == "true":
                return True
            return self.get_version() != "Unknown"
        except Exception:
            return False
