"""Transparent, click-through, Per-Monitor DPI Aware multi-cursor overlay for Windows."""

from __future__ import annotations

import ctypes
import queue
import sys
import time
from dataclasses import dataclass

from loguru import logger

CURSOR_COLORS = [
    "#38BDF8",
    "#A78BFA",
    "#FB7185",
    "#34D399",
    "#FBBF24",
    "#F472B6",
    "#22D3EE",
    "#FB923C",
]
TRANSPARENT_KEY = "#010203"

# Win32 extended window style flags for click-through transparent overlay
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4


def enable_per_monitor_dpi_awareness() -> str:
    """Enable Per-Monitor DPI Awareness on Windows to prevent high-DPI cursor offset.

    Returns the mode applied (or 'non-windows' on other platforms).
    """
    if sys.platform != "win32":
        return "non-windows"

    try:
        user32 = ctypes.windll.user32  # type: ignore[attr-defined]
        if hasattr(user32, "SetProcessDpiAwarenessContext"):
            if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)):
                return "per_monitor_v2"
    except Exception:
        pass

    try:
        shcore = ctypes.windll.shcore  # type: ignore[attr-defined]
        if shcore.SetProcessDpiAwareness(2) == 0:
            return "per_monitor_v1"
    except Exception:
        pass

    try:
        ctypes.windll.user32.SetProcessDPIAware()  # type: ignore[attr-defined]
        return "system_dpi_aware"
    except Exception:
        return "unaware"


def _get_process_basename(pid: int) -> str:
    """Return lowercase executable basename for a Win32 process ID, or '' on failure."""
    if sys.platform != "win32" or pid <= 0:
        return ""
    try:
        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        handle = kernel32.OpenProcess(0x1000, False, int(pid))
        if not handle:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(512)
            size = ctypes.c_uint(512)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                full_path = buf.value
                return full_path.rsplit("\\", 1)[-1].lower()
        finally:
            kernel32.CloseHandle(handle)
    except Exception:
        pass
    return ""


def _clamp_even_region(rx: int, ry: int, rw: int, rh: int) -> tuple[int, int, int, int]:
    """Clamp a screen capture region to primary screen bounds and align to even dimensions."""
    user32 = ctypes.windll.user32  # type: ignore[attr-defined]
    screen_w = user32.GetSystemMetrics(0)
    screen_h = user32.GetSystemMetrics(1)
    rx = max(0, rx)
    ry = max(0, ry)
    rw = max(2, rw)
    rh = max(2, rh)
    if screen_w > 0:
        rw = min(rw, max(2, screen_w - rx))
    if screen_h > 0:
        rh = min(rh, max(2, screen_h - ry))
    rw -= rw % 2
    rh -= rh % 2
    return (rx, ry, rw, rh)


def _find_illustrator_window_rect() -> tuple[int, int, int, int] | None:
    """Return the largest visible Illustrator window rect (x, y, width, height) in physical pixels."""
    if sys.platform != "win32":
        return None

    enable_per_monitor_dpi_awareness()
    try:
        import win32gui
        import win32process

        found: list[tuple[int, int, int, int]] = []

        def _enum_cb(hwnd: int, _extra: object) -> bool:
            if win32gui.IsWindowVisible(hwnd):
                title = win32gui.GetWindowText(hwnd)
                cls = win32gui.GetClassName(hwnd)
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                exe_name = _get_process_basename(pid)
                if (
                    "illustrator" in title.lower()
                    or "illustrator" in cls.lower()
                    or exe_name == "illustrator.exe"
                ):
                    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
                    w = right - left
                    h = bottom - top
                    if w > 400 and h > 300:
                        found.append((left, top, w, h))
            return True

        win32gui.EnumWindows(_enum_cb, None)
        if not found:
            return None

        logger.debug(f"Illustrator candidate windows: {found}")
        return max(found, key=lambda r: r[2] * r[3])
    except Exception as exc:
        logger.warning(f"Failed to enumerate Illustrator windows: {exc}")
        return None


def detect_illustrator_window_region(
    fallback: tuple[int, int, int, int] = (0, 0, 1920, 1080),
) -> tuple[int, int, int, int]:
    """Locate the full Illustrator application window region clamped to screen bounds."""
    if sys.platform != "win32":
        return fallback

    rect = _find_illustrator_window_rect()
    if rect is None:
        logger.info("No visible Illustrator window matched for recording; using fallback")
        return _clamp_even_region(*fallback)

    x, y, w, h = rect
    rx = max(0, x)
    ry = max(0, y)
    rw = (x + w) - rx
    rh = (y + h) - ry
    region = _clamp_even_region(rx, ry, rw, rh)
    logger.info(f"Detected Illustrator full window={(x, y, w, h)} -> record region={region}")
    return region


def detect_illustrator_canvas_region(
    fallback: tuple[int, int, int, int] = (80, 108, 2060, 1240),
    *,
    artboard_aspect: float | None = None,
    fit_scale: float = 0.87,
) -> tuple[int, int, int, int]:
    """Locate the Illustrator canvas viewport (optionally fitted to an artboard aspect ratio)."""
    if sys.platform != "win32":
        if artboard_aspect and artboard_aspect > 0:
            vx, vy, vw, vh = fallback
            max_w = vw * fit_scale
            max_h = vh * fit_scale
            if max_w / max_h > artboard_aspect:
                ah = max_h
                aw = ah * artboard_aspect
            else:
                aw = max_w
                ah = aw / artboard_aspect
            ax = int(round(vx + (vw - aw) / 2))
            ay = int(round(vy + (vh - ah) / 2))
            return (ax, ay, int(round(aw)) & ~1, int(round(ah)) & ~1)
        return fallback

    rect = _find_illustrator_window_rect()
    if rect is None:
        logger.info("No visible Illustrator window matched for canvas; using clamped fallback region")
        vx, vy, vw, vh = _clamp_even_region(*fallback)
    else:
        x, y, w, h = rect
        right_inset = 420 if w >= 2000 else 320
        vx = x + 68
        vy = y + 108
        vw = max(800, w - 68 - right_inset)
        vh = max(500, h - 108 - 65)
        vx, vy, vw, vh = _clamp_even_region(vx, vy, vw, vh)

    if artboard_aspect and artboard_aspect > 0:
        max_w = vw * fit_scale
        max_h = vh * fit_scale
        if max_w / max_h > artboard_aspect:
            ah = max_h
            aw = ah * artboard_aspect
        else:
            aw = max_w
            ah = aw / artboard_aspect
        ax = int(round(vx + (vw - aw) / 2))
        ay = int(round(vy + (vh - ah) / 2))
        region = _clamp_even_region(ax, ay, int(round(aw)), int(round(ah)))
        logger.info(f"Fitted overlay region={region} inside viewport={(vx, vy, vw, vh)} aspect={artboard_aspect:.3f}")
        return region

    logger.info(f"Detected Illustrator canvas region={(vx, vy, vw, vh)}")
    return (vx, vy, vw, vh)


def _perimeter_point(bounds: tuple[float, float, float, float], progress: float) -> tuple[float, float]:
    """Walk smoothly around normalized [left, top, right, bottom] bounds."""
    left, top, right, bottom = bounds
    w = max(right - left, 0.002)
    h = max(bottom - top, 0.002)
    dist = (progress % 1.0) * 2.0 * (w + h)
    if dist < w:
        return left + dist, top
    dist -= w
    if dist < h:
        return right, top + dist
    dist -= h
    if dist < w:
        return right - dist, bottom
    return left, bottom - (dist - w)


@dataclass
class OverlayEvent:
    """Message sent from the COM worker thread to the Tk overlay main thread."""

    kind: str  # "wave", "status", "done"
    wave_index: int = 0
    total_waves: int = 0
    duration_sec: float = 0.4
    targets: dict[int, tuple[float, float, float, float]] | None = None
    message: str = ""


class MultiCursorOverlay:
    """Borderless, click-through transparent window rendering animated multi-agent cursors.

    Runs Tkinter on the main thread while the single COM worker thread pushes OverlayEvent
    updates into `event_queue`.
    """

    def __init__(
        self,
        event_queue: queue.Queue[OverlayEvent],
        region: tuple[int, int, int, int],
        num_cursors: int = 4,
    ) -> None:
        self.event_queue = event_queue
        self.region = region  # (x, y, width, height) in physical screen pixels
        self.num_cursors = num_cursors
        self._active_targets: dict[int, tuple[float, float, float, float]] = {}
        self._wave_start = time.perf_counter()
        self._wave_duration = 0.4
        self._status = "AIForge Replay Ready"
        self._done = False

    @staticmethod
    def _apply_click_through(hwnd: int) -> None:
        """Apply WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW via Win32 API."""
        if sys.platform != "win32":
            return
        try:
            user32 = ctypes.windll.user32  # type: ignore[attr-defined]
            current = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            updated = current | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOPMOST | WS_EX_TOOLWINDOW
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, updated)
        except Exception as exc:
            logger.warning(f"Failed to set click-through window flags: {exc}")

    def run_mainloop(self) -> None:
        """Start the overlay UI loop on the main thread until a 'done' event arrives."""
        dpi_mode = enable_per_monitor_dpi_awareness()
        logger.debug(f"Overlay DPI awareness mode: {dpi_mode}")

        import tkinter as tk

        rx, ry, rw, rh = self.region
        root = tk.Tk()
        root.title("AIForge Multi-Cursor Replay")
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.configure(bg=TRANSPARENT_KEY)
        if sys.platform == "win32":
            root.attributes("-transparentcolor", TRANSPARENT_KEY)
        root.geometry(f"{rw}x{rh}+{rx}+{ry}")

        canvas = tk.Canvas(root, bg=TRANSPARENT_KEY, highlightthickness=0, width=rw, height=rh)
        canvas.pack(fill="both", expand=True)
        root.update_idletasks()

        if sys.platform == "win32":
            hwnd = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()  # type: ignore[attr-defined]
            self._apply_click_through(hwnd)

        def _draw_cursor(agent_id: int, px: float, py: float) -> None:
            color = CURSOR_COLORS[agent_id % len(CURSOR_COLORS)]
            # Pointer arrow polygon
            pts = [
                px, py,
                px, py + 20,
                px + 6, py + 15,
                px + 12, py + 24,
                px + 15, py + 22,
                px + 9, py + 13,
                px + 16, py + 13,
            ]
            canvas.create_polygon(pts, fill=color, outline="#0F172A", width=1.5)
            # Agent pill badge
            bx, by = px + 18, py + 14
            canvas.create_rectangle(bx, by, bx + 58, by + 20, fill=color, outline="#0F172A", width=1)
            canvas.create_text(
                bx + 29,
                by + 10,
                text=f"AI-{agent_id + 1}",
                fill="#0F172A",
                font=("Segoe UI", 8, "bold"),
            )

        def _tick() -> None:
            try:
                while True:
                    ev = self.event_queue.get_nowait()
                    if ev.kind == "wave":
                        self._active_targets = ev.targets or {}
                        self._wave_start = time.perf_counter()
                        self._wave_duration = max(ev.duration_sec, 0.05)
                        self._status = f"Wave {ev.wave_index + 1}/{ev.total_waves}"
                    elif ev.kind == "status":
                        self._status = ev.message
                    elif ev.kind == "done":
                        self._done = True
                        root.after(250, root.destroy)
                        return
            except queue.Empty:
                pass

            canvas.delete("all")
            elapsed = time.perf_counter() - self._wave_start
            progress = min(1.0, elapsed / self._wave_duration)

            for agent_id, norm_box in self._active_targets.items():
                nx, ny = _perimeter_point(norm_box, progress)
                _draw_cursor(agent_id, nx * rw, ny * rh)

            # Minimal status HUD in top-left corner of overlay
            canvas.create_rectangle(12, 12, 220, 40, fill="#0F172A", outline="#38BDF8", width=1)
            canvas.create_text(
                116,
                26,
                text=self._status,
                fill="#F8FAFC",
                font=("Segoe UI", 9, "bold"),
            )

            if not self._done:
                root.after(16, _tick)  # ~60 FPS

        root.after(16, _tick)
        root.mainloop()
