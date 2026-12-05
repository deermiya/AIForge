"""Optional FFmpeg screen recorder for `aiforge-replay` demo sessions."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from loguru import logger

from aiforge.bridges.base import guard_output_path


class FFmpegRecorder:
    """Thin wrapper around ffmpeg screen capture with overwrite protection."""

    def __init__(
        self,
        output_path: str | Path,
        *,
        region: tuple[int, int, int, int] | None = None,
        fps: int = 30,
        overwrite: bool = False,
    ) -> None:
        self.output_path = guard_output_path(output_path, overwrite=overwrite)
        self.region = region
        self.fps = fps
        self.overwrite = overwrite
        self._proc: subprocess.Popen[bytes] | None = None
        self._stderr_file: Any = None

    def build_command(self) -> list[str]:
        """Construct the platform-specific ffmpeg command line."""
        ffmpeg_bin = shutil.which("ffmpeg") or "ffmpeg"
        cmd = [ffmpeg_bin, "-y" if self.overwrite else "-n", "-nostats", "-loglevel", "warning"]

        if sys.platform == "win32":
            cmd.extend(["-f", "gdigrab", "-framerate", str(self.fps)])
            if self.region is not None:
                rx, ry, rw, rh = self.region
                # libx264 requires even width/height
                rw -= rw % 2
                rh -= rh % 2
                cmd.extend(["-offset_x", str(rx), "-offset_y", str(ry), "-video_size", f"{rw}x{rh}"])
            cmd.extend(["-i", "desktop"])
        elif sys.platform == "darwin":
            cmd.extend(["-f", "avfoundation", "-framerate", str(self.fps), "-i", "1:none"])
        else:
            raise RuntimeError(f"FFmpeg screen recording is not configured for platform '{sys.platform}'")

        cmd.extend(
            [
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(self.output_path),
            ]
        )
        return cmd

    def start(self) -> None:
        """Start recording in a background ffmpeg subprocess."""
        if shutil.which("ffmpeg") is None:
            raise RuntimeError("ffmpeg not found in PATH. Install ffmpeg to enable --record.")
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        cmd = self.build_command()
        logger.info(f"Starting FFmpeg recording -> {self.output_path}")
        self._stderr_file = tempfile.TemporaryFile(mode="w+b")
        try:
            self._proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=self._stderr_file,
            )
        except Exception:
            self._stderr_file.close()
            self._stderr_file = None
            raise

    def stop(self, timeout: float = 15.0) -> None:
        """Gracefully finalize the MP4 container by sending 'q' to ffmpeg stdin."""
        if self._proc is None:
            return
        try:
            if self._proc.stdin and not self._proc.stdin.closed:
                try:
                    self._proc.stdin.write(b"q\n")
                    self._proc.stdin.flush()
                except OSError:
                    pass
                try:
                    self._proc.stdin.close()
                except OSError:
                    pass
            self._proc.wait(timeout=timeout)
            if self._proc.returncode not in (0, None) and self._stderr_file is not None:
                self._stderr_file.seek(0)
                err_msg = self._stderr_file.read(4000).decode("utf-8", errors="replace").strip()
                logger.warning(f"FFmpeg exited with code {self._proc.returncode}: {err_msg}")
            else:
                logger.info(f"Saved replay video to {self.output_path}")
        except subprocess.TimeoutExpired:
            logger.warning("FFmpeg did not exit gracefully; terminating")
            self._proc.terminate()
            self._proc.wait(timeout=3.0)
        finally:
            if self._stderr_file is not None:
                try:
                    self._stderr_file.close()
                except OSError:
                    pass
                self._stderr_file = None
            self._proc = None
