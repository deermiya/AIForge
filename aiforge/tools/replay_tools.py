"""Multi-cursor swarm replay MCP tool (`replay_spec`)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from loguru import logger
from pydantic import ValidationError

from aiforge.bridges import GuardrailError, get_bridge, guard_output_path
from aiforge.decorators import debug_tool, log_tool_call
from aiforge.registry import register_tool
from aiforge.replay.overlay import detect_illustrator_canvas_region
from aiforge.replay.planner import SpatialChunkPlanner
from aiforge.replay.runner import ReplayRunner
from aiforge.spec import DesignSpec

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def _parse_grid_str(raw: str) -> tuple[int, int]:
    parts = raw.lower().strip().split("x")
    if len(parts) != 2:
        raise ValueError(f"grid must be in COLSxROWS format (e.g. '3x2'), got '{raw}'")
    cols, rows = int(parts[0]), int(parts[1])
    if cols <= 0 or rows <= 0:
        raise ValueError(f"grid cols and rows must be positive, got '{raw}'")
    return cols, rows


def _resolve_workspace_path(raw_path: str, *, must_exist: bool = False) -> Path:
    candidate = Path(raw_path)
    if not candidate.is_absolute():
        if must_exist and candidate.exists():
            return candidate.resolve()
        return (_PROJECT_ROOT / candidate).resolve()
    return candidate


def register(mcp) -> list[str]:
    """Register the multi-cursor swarm `replay_spec` MCP tool."""
    registered_tools = []

    @debug_tool
    @log_tool_call
    def replay_spec(
        spec: dict[str, Any] | str | None = None,
        spec_path: str | None = None,
        grid: str = "3x2",
        num_cursors: int | None = None,
        wave_delay_ms: int = 350,
        region: list[int] | None = None,
        enable_overlay: bool = True,
        record_path: str | None = None,
        overwrite_recording: bool = False,
    ) -> dict[str, Any]:
        """Render a DesignSpec in spatial multi-cursor waves with optional transparent overlay and MP4 recording.

        Accepts either an inline `spec` (dict or JSON string) or a `spec_path` to a JSON file.
        When `enable_overlay=True` or `record_path` is provided, spawns a dedicated child process
        in the interactive desktop session so Tkinter's mainloop runs safely on its main thread.

        Args:
            spec: Inline DesignSpec dictionary or JSON string.
            spec_path: Path to a DesignSpec JSON file (absolute or relative to the AIForge root).
            grid: Spatial grid as 'COLSxROWS' (default '3x2').
            num_cursors: Number of virtual cursors (default cols * rows).
            wave_delay_ms: Delay between spatial waves in milliseconds (default 350).
            region: Optional [x, y, width, height] screen capture/overlay region in pixels.
            enable_overlay: Show the click-through multi-cursor overlay on screen (default True).
            record_path: Optional output MP4 path (relative paths resolve under AIForge root).
            overwrite_recording: Allow overwriting an existing `record_path` file.
        """
        if spec is None and not spec_path:
            return {"success": False, "error": "Provide either 'spec' or 'spec_path'."}

        try:
            cols, rows = _parse_grid_str(grid)
        except ValueError as exc:
            return {"success": False, "error": str(exc)}

        if num_cursors is not None and num_cursors <= 0:
            return {"success": False, "error": "num_cursors must be positive"}

        resolved_region_tuple: tuple[int, int, int, int] | None = None
        if region is not None:
            if len(region) != 4 or region[2] <= 0 or region[3] <= 0:
                return {"success": False, "error": f"region must be [x, y, width, height] with width/height > 0, got {region}"}
            resolved_region_tuple = (int(region[0]), int(region[1]), int(region[2]), int(region[3]))

        resolved_spec_file: Path | None = None
        try:
            if spec is not None:
                raw_data = json.loads(spec) if isinstance(spec, str) else spec
            else:
                resolved_spec_file = _resolve_workspace_path(str(spec_path), must_exist=True)
                if not resolved_spec_file.is_file():
                    return {"success": False, "error": f"Spec file not found: {resolved_spec_file}"}
                raw_data = json.loads(resolved_spec_file.read_text(encoding="utf-8"))
            design_spec = DesignSpec.model_validate(raw_data)
        except (json.JSONDecodeError, ValidationError, OSError) as exc:
            logger.error(f"replay_spec validation failed: {exc}")
            return {"success": False, "error": f"Invalid DesignSpec: {exc}"}

        resolved_record_path: Path | None = None
        if record_path is not None:
            try:
                resolved_record_path = guard_output_path(
                    _resolve_workspace_path(record_path),
                    overwrite=overwrite_recording,
                )
            except GuardrailError as exc:
                return {"success": False, "error": str(exc)}

        waves = SpatialChunkPlanner(cols=cols, rows=rows, num_cursors=num_cursors).plan(design_spec)
        bridge = get_bridge()

        # Run in-process when headless/no-recording or during unit tests with FakeBridge.
        if (not enable_overlay and resolved_record_path is None) or bridge.platform_name == "test":
            run_region = resolved_region_tuple or detect_illustrator_canvas_region()
            runner = ReplayRunner(
                design_spec,
                bridge=bridge,
                grid=(cols, rows),
                num_cursors=num_cursors,
                wave_delay_ms=wave_delay_ms,
                region=run_region,
                enable_overlay=False,
                record_path=resolved_record_path,
                overwrite_recording=overwrite_recording,
            )
            summary = runner.run()
            summary.setdefault("region", list(run_region))
            if resolved_record_path is not None:
                summary["record_path"] = str(resolved_record_path)
            return summary

        tmp_spec_path: Path | None = None
        try:
            if resolved_spec_file is None:
                with tempfile.NamedTemporaryFile(
                    mode="w",
                    encoding="utf-8",
                    suffix=".json",
                    prefix="aiforge_replay_",
                    delete=False,
                ) as tmp:
                    tmp.write(json.dumps(design_spec.model_dump(mode="json"), ensure_ascii=False))
                    tmp_spec_path = Path(tmp.name)
                target_spec = tmp_spec_path
            else:
                target_spec = resolved_spec_file

            cmd = [
                sys.executable,
                "-m",
                "aiforge.replay.cli",
                str(target_spec),
                "--grid",
                f"{cols}x{rows}",
                "--delay",
                str(max(wave_delay_ms, 0)),
            ]
            if num_cursors is not None:
                cmd.extend(["--cursors", str(num_cursors)])
            if resolved_region_tuple is not None:
                cmd.extend(["--region", ",".join(str(v) for v in resolved_region_tuple)])
            if not enable_overlay:
                cmd.append("--no-overlay")
            if resolved_record_path is not None:
                cmd.extend(["--record", str(resolved_record_path)])
            if overwrite_recording:
                cmd.append("--overwrite")

            env = os.environ.copy()
            existing_pp = env.get("PYTHONPATH", "")
            root_str = str(_PROJECT_ROOT)
            if root_str not in existing_pp.split(os.pathsep):
                env["PYTHONPATH"] = f"{root_str}{os.pathsep}{existing_pp}" if existing_pp else root_str
            env.setdefault("PYTHONIOENCODING", "utf-8")

            timeout_sec = max(180.0, len(waves) * (max(wave_delay_ms, 0) / 1000.0 + 6.0) + 60.0)
            proc = subprocess.run(
                cmd,
                cwd=root_str,
                env=env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_sec,
            )

            stdout_text = proc.stdout.strip()
            if stdout_text:
                try:
                    parsed = json.loads(stdout_text)
                    if isinstance(parsed, dict):
                        if resolved_record_path is not None:
                            parsed["record_path"] = str(resolved_record_path)
                        return parsed
                except json.JSONDecodeError:
                    pass

            return {
                "success": False,
                "error": f"Replay subprocess exited with code {proc.returncode}",
                "stdout": stdout_text[-1000:] if stdout_text else "",
                "stderr": proc.stderr.strip()[-2000:] if proc.stderr else "",
            }
        except Exception as exc:
            logger.error(f"replay_spec failed: {exc}")
            return {"success": False, "error": str(exc)}
        finally:
            if tmp_spec_path is not None and tmp_spec_path.exists():
                try:
                    tmp_spec_path.unlink()
                except OSError:
                    pass

    registered_tools.append(register_tool(mcp, replay_spec, "replay_spec"))
    return registered_tools
