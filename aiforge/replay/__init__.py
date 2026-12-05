"""Standalone multi-cursor demonstration replay mode (`aiforge-replay`)."""

from aiforge.replay.overlay import (
    MultiCursorOverlay,
    OverlayEvent,
    detect_illustrator_canvas_region,
    detect_illustrator_window_region,
    enable_per_monitor_dpi_awareness,
)
from aiforge.replay.planner import ReplayTask, ReplayWave, SpatialChunkPlanner
from aiforge.replay.recorder import FFmpegRecorder
from aiforge.replay.runner import ReplayRunner

__all__ = [
    "FFmpegRecorder",
    "MultiCursorOverlay",
    "OverlayEvent",
    "ReplayRunner",
    "ReplayTask",
    "ReplayWave",
    "SpatialChunkPlanner",
    "detect_illustrator_canvas_region",
    "detect_illustrator_window_region",
    "enable_per_monitor_dpi_awareness",
]
