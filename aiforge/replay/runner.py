"""Multi-cursor replay runner coordinating single COM worker + transparent overlay + optional ffmpeg."""

from __future__ import annotations

import queue
import threading
import time
from pathlib import Path
from typing import Any

from loguru import logger

from aiforge.bridges import IllustratorBridge, TimeoutTier, get_bridge
from aiforge.replay.overlay import MultiCursorOverlay, OverlayEvent
from aiforge.replay.planner import ReplayWave, SpatialChunkPlanner
from aiforge.replay.recorder import FFmpegRecorder
from aiforge.spec import DesignSpec, compile_render_jsx


class ReplayRunner:
    """Executes a DesignSpec in paced spatial waves on a single Illustrator thread."""

    def __init__(
        self,
        spec: DesignSpec,
        *,
        bridge: IllustratorBridge | None = None,
        grid: tuple[int, int] = (2, 2),
        num_cursors: int | None = None,
        wave_delay_ms: int = 350,
        region: tuple[int, int, int, int] = (120, 120, 1280, 720),
        record_region: tuple[int, int, int, int] | None = None,
        enable_overlay: bool = True,
        record_path: str | Path | None = None,
        overwrite_recording: bool = False,
    ) -> None:
        self.spec = spec
        self.bridge = bridge or get_bridge()
        self.planner = SpatialChunkPlanner(cols=grid[0], rows=grid[1], num_cursors=num_cursors)
        self.wave_delay_sec = max(wave_delay_ms, 0) / 1000.0
        self.region = region
        self.record_region = record_region or region
        self.enable_overlay = enable_overlay
        self.record_path = record_path
        self.overwrite_recording = overwrite_recording

    def _run_waves(
        self,
        waves: list[ReplayWave],
        event_queue: queue.Queue[OverlayEvent] | None,
        summary: dict[str, Any],
    ) -> None:
        total = len(waves)
        rendered_total = 0
        warnings: list[str] = []

        try:
            for idx, wave in enumerate(waves):
                if event_queue is not None:
                    targets = {task.agent_id: task.norm_bounds for task in wave.tasks}
                    event_queue.put(
                        OverlayEvent(
                            kind="wave",
                            wave_index=idx,
                            total_waves=total,
                            duration_sec=max(self.wave_delay_sec, 0.25),
                            targets=targets,
                        )
                    )

                sub_spec = wave.to_sub_spec(self.spec)
                script, _ = compile_render_jsx(
                    sub_spec,
                    create_document=(idx == 0),
                    artboard_index=0,
                )
                report = self.bridge.run_jsx_json(
                    script,
                    tier=TimeoutTier.HEAVY,
                    auto_focus=sub_spec.contains_text(),
                )
                if idx == 0:
                    logger.info("wave_0_done")
                rendered_total += int(report.get("rendered_count", 0))
                warnings.extend(report.get("warnings", []))

                if self.wave_delay_sec > 0 and idx < total - 1:
                    time.sleep(self.wave_delay_sec)

            logger.info("all_waves_done")
            summary.update(
                {
                    "success": True,
                    "waves_executed": total,
                    "rendered_count": rendered_total,
                    "warnings": warnings,
                }
            )
        except Exception as exc:
            logger.error(f"Replay wave failed: {exc}")
            summary.update({"success": False, "error": str(exc)})
        finally:
            if event_queue is not None:
                event_queue.put(OverlayEvent(kind="done"))

    def run(self) -> dict[str, Any]:
        """Run the full replay session (with optional overlay and ffmpeg recording)."""
        waves = self.planner.plan(self.spec)
        if not waves:
            return {"success": True, "waves_executed": 0, "rendered_count": 0, "warnings": []}

        if (self.enable_overlay or self.record_path is not None) and self.bridge.platform_name != "test":
            self.bridge.focus_window()

        recorder: FFmpegRecorder | None = None
        if self.record_path is not None:
            recorder = FFmpegRecorder(
                self.record_path,
                region=self.record_region,
                overwrite=self.overwrite_recording,
            )
            logger.info("before_recorder_start")
            recorder.start()
            logger.info("after_recorder_start")

        summary: dict[str, Any] = {}
        try:
            if not self.enable_overlay:
                self._run_waves(waves, None, summary)
            else:
                ev_queue: queue.Queue[OverlayEvent] = queue.Queue()
                worker = threading.Thread(
                    target=self._run_waves,
                    args=(waves, ev_queue, summary),
                    daemon=True,
                    name="aiforge-replay-worker",
                )
                worker.start()
                overlay = MultiCursorOverlay(
                    event_queue=ev_queue,
                    region=self.region,
                    num_cursors=self.planner.num_cursors,
                )
                overlay.run_mainloop()
                worker.join(timeout=10.0)
        finally:
            if recorder is not None:
                recorder.stop()
                logger.info("after_recorder_stop")

        return summary
