"""Spatial grid chunking planner for multi-cursor replay mode."""

from __future__ import annotations

from dataclasses import dataclass, field

from aiforge.spec.models import (
    DesignSpec,
    GroupItem,
    ImageItem,
    LayerSpec,
    ShapeItem,
    SpecItem,
    TextItem,
)


def _item_bounds(item: SpecItem) -> tuple[float, float, float, float]:
    """Extract top-left (x, y, width, height) for any SpecItem."""
    if isinstance(item, TextItem | ImageItem):
        x, y, w, h = item.bounds
        return (x, y, w, h)
    if isinstance(item, ShapeItem):
        if item.bounds is not None:
            x, y, w, h = item.bounds
            return (x, y, w, h)
        if item.points:
            xs = [p[0] for p in item.points]
            ys = [p[1] for p in item.points]
            min_x, max_x = min(xs), max(xs)
            min_y, max_y = min(ys), max(ys)
            return (min_x, min_y, max(max_x - min_x, 1.0), max(max_y - min_y, 1.0))
    if isinstance(item, GroupItem) and item.items:
        boxes = [_item_bounds(child) for child in item.items]
        min_x = min(b[0] for b in boxes)
        min_y = min(b[1] for b in boxes)
        max_x = max(b[0] + b[2] for b in boxes)
        max_y = max(b[1] + b[3] for b in boxes)
        return (min_x, min_y, max(max_x - min_x, 1.0), max(max_y - min_y, 1.0))
    return (0.0, 0.0, 1.0, 1.0)


@dataclass
class ReplayTask:
    """One atomic drawable item assigned to a virtual cursor."""

    agent_id: int
    layer_name: str
    layer_visible: bool
    layer_locked: bool
    item: SpecItem
    norm_bounds: tuple[float, float, float, float]  # normalized [left, top, right, bottom] in 0..1


@dataclass
class ReplayWave:
    """One synchronized batch drawn by the COM worker while cursors animate in parallel."""

    wave_index: int
    tasks: list[ReplayTask] = field(default_factory=list)

    def to_sub_spec(self, base_spec: DesignSpec) -> DesignSpec:
        """Build a minimal DesignSpec containing only this wave's items grouped by layer."""
        layer_buckets: dict[str, LayerSpec] = {}
        for task in self.tasks:
            if task.layer_name not in layer_buckets:
                layer_buckets[task.layer_name] = LayerSpec(
                    name=task.layer_name,
                    visible=task.layer_visible,
                    locked=False,  # keep unlocked during incremental waves
                    items=[],
                )
            layer_buckets[task.layer_name].items.append(task.item)
        return DesignSpec(
            document=base_spec.document,
            layers=list(layer_buckets.values()),
        )


class SpatialChunkPlanner:
    """Partition a DesignSpec into spatial grid cells and interleave into multi-cursor waves."""

    def __init__(self, cols: int = 2, rows: int = 2, num_cursors: int | None = None) -> None:
        if cols <= 0 or rows <= 0:
            raise ValueError("grid cols and rows must be positive integers")
        self.cols = cols
        self.rows = rows
        self.num_cursors = num_cursors if num_cursors is not None else cols * rows
        if self.num_cursors <= 0:
            raise ValueError("num_cursors must be positive")

    def plan(self, spec: DesignSpec) -> list[ReplayWave]:
        """Build ordered ReplayWaves while preserving layer z-order and spatial locality."""
        spec.ensure_unique_names()
        ab = spec.document.artboards[0]
        ab_w = max(ab.width, 1.0)
        ab_h = max(ab.height, 1.0)

        waves: list[ReplayWave] = []
        wave_idx = 0

        for layer in spec.layers:
            if not layer.items:
                continue

            # Assign each top-level item in the layer to a grid cell / virtual cursor
            agent_queues: dict[int, list[ReplayTask]] = {i: [] for i in range(self.num_cursors)}
            for item in layer.items:
                x, y, w, h = _item_bounds(item)
                cx = min(max((x + w / 2.0) / ab_w, 0.0), 0.9999)
                cy = min(max((y + h / 2.0) / ab_h, 0.0), 0.9999)
                col = int(cx * self.cols)
                row = int(cy * self.rows)
                cell_id = row * self.cols + col
                agent_id = cell_id % self.num_cursors

                norm_bounds = (
                    max(0.0, min(1.0, x / ab_w)),
                    max(0.0, min(1.0, y / ab_h)),
                    max(0.0, min(1.0, (x + w) / ab_w)),
                    max(0.0, min(1.0, (y + h) / ab_h)),
                )
                agent_queues[agent_id].append(
                    ReplayTask(
                        agent_id=agent_id,
                        layer_name=layer.name,
                        layer_visible=layer.visible,
                        layer_locked=layer.locked,
                        item=item,
                        norm_bounds=norm_bounds,
                    )
                )

            # Interleave one item per active cursor into each synchronized wave
            max_depth = max((len(q) for q in agent_queues.values()), default=0)
            for step in range(max_depth):
                batch: list[ReplayTask] = []
                for agent_id in range(self.num_cursors):
                    q = agent_queues[agent_id]
                    if step < len(q):
                        batch.append(q[step])
                if batch:
                    waves.append(ReplayWave(wave_index=wave_idx, tasks=batch))
                    wave_idx += 1

        return waves
