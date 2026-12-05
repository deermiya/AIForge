"""Coordinate normalization between top-left canvas space and Illustrator's inverted Y-axis."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from aiforge.spec.models import DesignSpec, GroupItem, ImageItem, ShapeItem, SpecItem, TextItem


@dataclass(frozen=True)
class ArtboardTransform:
    """Maps top-left origin coordinates (x right, y down) to Illustrator document coordinates (y up).

    In Adobe Illustrator, `artboardRect` is `[left, top, right, bottom]` where `top > bottom`.
    A top-left point `(x, y)` on the artboard maps to:
        ai_x = ab_left + x
        ai_y = ab_top - y
    """

    ab_left: float
    ab_top: float
    ab_right: float
    ab_bottom: float

    @property
    def width(self) -> float:
        return abs(self.ab_right - self.ab_left)

    @property
    def height(self) -> float:
        return abs(self.ab_top - self.ab_bottom)

    @classmethod
    def from_dimensions(cls, width: float, height: float, x: float = 0.0, y: float = 0.0) -> ArtboardTransform:
        """Construct transform for a newly created artboard of size width x height."""
        return cls(ab_left=x, ab_top=y + height, ab_right=x + width, ab_bottom=y)

    @classmethod
    def from_artboard_rect(cls, rect: list[float] | tuple[float, float, float, float]) -> ArtboardTransform:
        """Construct transform from Illustrator's native [left, top, right, bottom] artboardRect."""
        if len(rect) != 4:
            raise ValueError(f"artboardRect must have 4 numbers, got {rect}")
        return cls(ab_left=float(rect[0]), ab_top=float(rect[1]), ab_right=float(rect[2]), ab_bottom=float(rect[3]))

    def to_ai_point(self, x: float, y: float) -> list[float]:
        """Convert top-left (x, y) to Illustrator [ai_x, ai_y]."""
        return [round(self.ab_left + x, 4), round(self.ab_top - y, 4)]

    def to_ai_rect(self, bounds: list[float]) -> dict[str, float]:
        """Convert top-left [x, y, w, h] to Illustrator {left, top, width, height}."""
        x, y, w, h = bounds
        return {
            "left": round(self.ab_left + x, 4),
            "top": round(self.ab_top - y, 4),
            "width": round(w, 4),
            "height": round(h, 4),
        }

    def from_ai_geometric_bounds(self, gbounds: list[float]) -> list[float]:
        """Convert Illustrator geometricBounds [left, top, right, bottom] back to top-left [x, y, w, h]."""
        left, top, right, bottom = gbounds
        x = round(left - self.ab_left, 4)
        y = round(self.ab_top - top, 4)
        w = round(abs(right - left), 4)
        h = round(abs(top - bottom), 4)
        return [x, y, w, h]


def _normalize_item(item: SpecItem) -> dict[str, Any]:
    """Serialize a validated SpecItem into a clean dict for the ES3 JSX renderer.

    Coordinates are kept in artboard-relative top-left space and converted against the live
    `doc.artboards[artboard_index].artboardRect` at render time via `_toPoint` / `_toTop`,
    while Python also computes explicit artboard-space bounds for every item.
    """
    data = item.model_dump(mode="json")
    if isinstance(item, ShapeItem):
        if item.closed is None:
            data["closed"] = item.shape_type not in ("line", "polyline")
    elif isinstance(item, TextItem):
        pass
    elif isinstance(item, ImageItem):
        pass
    elif isinstance(item, GroupItem):
        data["items"] = [_normalize_item(child) for child in item.items]
    return data


def normalize_spec_payload(spec: DesignSpec) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Ensure unique names and return a normalized JSON-serializable payload + object registry."""
    registry = spec.ensure_unique_names()
    payload = {
        "document": spec.document.model_dump(mode="json"),
        "layers": [
            {
                "name": layer.name,
                "visible": layer.visible,
                "locked": layer.locked,
                "items": [_normalize_item(item) for item in layer.items],
            }
            for layer in spec.layers
        ],
    }
    return payload, registry
