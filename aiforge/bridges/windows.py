"""Windows COM bridge for Adobe Illustrator (pywin32)."""

from __future__ import annotations

import os
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeoutError
from typing import Any

from loguru import logger
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from aiforge.bridges.base import (
    BridgeError,
    BridgeTimeoutError,
    IllustratorBridge,
    TimeoutTier,
    check_script_guardrails,
    needs_foreground_focus,
    resolve_timeout,
)

# Inline DoJavaScript can hit COM BSTR/encoding issues on large or non-ASCII scripts;
# use a temporary UTF-8 .jsx file via DoJavaScriptFile above this threshold.
_INLINE_SCRIPT_LIMIT = 8000


class WinCOMBridge(IllustratorBridge):
    """Illustrator bridge backed by Windows COM (pywin32) on a dedicated STA thread."""

    platform_name = "windows"

    def __init__(self, prog_id: str = "Illustrator.Application") -> None:
        self._prog_id = prog_id
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="aiforge-com")
        self._com_lock = threading.Lock()
        self._app: Any = None
        self._version_cache: str | None = None

    def _ensure_com_app(self) -> Any:
        """Initialize COM on the worker thread and return Illustrator.Application."""
        import pythoncom
        import win32com.client

        pythoncom.CoInitialize()
        if self._app is None:
            logger.info(f"Connecting to {self._prog_id} via Windows COM...")
            try:
                self._app = win32com.client.GetActiveObject(self._prog_id)
            except Exception:
                self._app = win32com.client.Dispatch(self._prog_id)
            logger.info("Connected to Adobe Illustrator via Windows COM")
        return self._app

    def _reset_app(self) -> None:
        self._app = None

    def focus_window(self) -> bool:
        """Briefly bring Adobe Illustrator to the foreground on Windows."""
        target_pid: int | None = None
        try:
            import ctypes

            import win32con
            import win32gui
            import win32process

            def _is_illustrator_pid(pid: int) -> bool:
                if pid <= 0:
                    return False
                try:
                    kernel32 = ctypes.windll.kernel32
                    handle = kernel32.OpenProcess(0x1000, False, int(pid))
                    if not handle:
                        return False
                    try:
                        buf = ctypes.create_unicode_buffer(512)
                        size = ctypes.c_uint(512)
                        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                            return buf.value.rsplit("\\", 1)[-1].lower() == "illustrator.exe"
                    finally:
                        kernel32.CloseHandle(handle)
                except Exception:
                    return False
                return False

            candidates: list[tuple[bool, bool, int, int, int, str]] = []

            def _enum_cb(hwnd: int, _extra: Any) -> bool:
                if win32gui.IsWindowVisible(hwnd):
                    title = win32gui.GetWindowText(hwnd)
                    cls = win32gui.GetClassName(hwnd)
                    _, pid = win32process.GetWindowThreadProcessId(hwnd)
                    if (
                        "illustrator" in title.lower()
                        or "illustrator" in cls.lower()
                        or _is_illustrator_pid(pid)
                    ):
                        is_iconic = bool(win32gui.IsIconic(hwnd))
                        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
                        area = max(0, right - left) * max(0, bottom - top)
                        if is_iconic or area > 10000:
                            is_unowned = win32gui.GetWindow(hwnd, win32con.GW_OWNER) == 0
                            candidates.append((is_unowned, not is_iconic, area, hwnd, pid, title))
                return True

            win32gui.EnumWindows(_enum_cb, None)
            if candidates:
                is_unowned, not_iconic, area, hwnd, target_pid, title = max(
                    candidates, key=lambda item: (item[0], item[1], item[2])
                )
                is_iconic = not not_iconic
                logger.info(
                    f"Matched Illustrator window hwnd={hwnd} pid={target_pid} "
                    f"iconic={is_iconic} unowned={is_unowned} area={area} title={title!r}"
                )
                if is_iconic:
                    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
                    time.sleep(0.25)

                user32 = ctypes.windll.user32
                kernel32 = ctypes.windll.kernel32
                fg_hwnd = user32.GetForegroundWindow()
                fg_tid = user32.GetWindowThreadProcessId(fg_hwnd, None) if fg_hwnd else 0
                cur_tid = kernel32.GetCurrentThreadId()
                attached = False
                try:
                    if fg_tid and fg_tid != cur_tid:
                        attached = bool(user32.AttachThreadInput(fg_tid, cur_tid, True))
                    win32gui.BringWindowToTop(hwnd)
                    win32gui.SetForegroundWindow(hwnd)
                except Exception as fg_exc:
                    logger.debug(f"SetForegroundWindow raised: {fg_exc}")
                finally:
                    if attached:
                        user32.AttachThreadInput(fg_tid, cur_tid, False)

                time.sleep(0.15)
                if user32.GetForegroundWindow() == hwnd:
                    logger.info("Illustrator window brought to foreground via Win32")
                    return True
        except Exception as exc:
            logger.debug(f"win32gui focus failed, trying WScript.Shell fallback: {exc}")

        try:
            import win32com.client

            shell = win32com.client.Dispatch("WScript.Shell")
            activated = bool(target_pid and shell.AppActivate(int(target_pid)))
            if not activated:
                activated = bool(shell.AppActivate("Adobe Illustrator"))
            if activated:
                time.sleep(0.15)
            logger.info(f"WScript.Shell AppActivate(pid={target_pid}) -> {activated}")
            return activated
        except Exception as exc:
            logger.warning(f"Could not focus Illustrator window: {exc}")
            return False

    def _exec_in_worker(self, script: str, should_focus: bool) -> Any:
        if should_focus:
            self.focus_window()

        app = self._ensure_com_app()
        use_file = len(script) > _INLINE_SCRIPT_LIMIT or not script.isascii()

        if not use_file:
            return app.DoJavaScript(script)

        tmp_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8-sig",
                suffix=".jsx",
                prefix="aiforge_",
                delete=False,
            ) as tmp:
                tmp.write(script)
                tmp_path = tmp.name
            return app.DoJavaScriptFile(tmp_path)
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    @retry(
        retry=retry_if_exception_type(ConnectionError),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.8, min=0.8, max=5.0),
        reraise=True,
    )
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
        if should_focus:
            logger.debug("Text/menu operation detected; activating Illustrator foreground window")

        with self._com_lock:
            future = self._executor.submit(self._exec_in_worker, script, should_focus)
            try:
                return future.result(timeout=effective_timeout)
            except FuturesTimeoutError as exc:
                self._reset_app()
                raise BridgeTimeoutError(
                    f"ExtendScript execution timed out after {effective_timeout:.1f}s "
                    f"(tier={tier}). Illustrator may still be busy — inspect document state "
                    "before retrying to avoid duplicate edits."
                ) from exc
            except Exception as exc:
                msg = str(exc)
                if any(code in msg for code in ("-2147023174", "RPC server", "800706BA", "80080005")):
                    self._reset_app()
                    raise ConnectionError(f"Illustrator COM connection lost: {exc}") from exc
                raise BridgeError(f"Illustrator COM execution error: {exc}") from exc

    def get_version(self) -> str:
        if self._version_cache:
            return self._version_cache
        try:
            ver = self.run_jsx("app.version;", tier=TimeoutTier.NORMAL, auto_focus=False)
            self._version_cache = str(ver)
            return self._version_cache
        except Exception:
            return "Unknown"

    def is_running(self) -> bool:
        try:
            import win32com.client

            win32com.client.GetActiveObject(self._prog_id)
            return True
        except Exception:
            try:
                ver = self.get_version()
                return ver != "Unknown"
            except Exception:
                return False
