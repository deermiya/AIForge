"""Pydantic v2 schema for AIForge structured vector reconstruction specs."""

from __future__ import annotations

import re
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

_HEX_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


def normalize_hex_color(value: str) -> str:
    """Normalize '#RGB' or '#RRGGBB' (or 'none') to uppercase '#RRGGBB' or 'none'."""
    cleaned = value.strip()
    if cleaned.lower() == "none":
        return "none"
    if not cleaned.startswith("#"):
        cleaned = f"#{cleaned}"
    if not _HEX_RE.match(cleaned):
        raise ValueError(f"Invalid hex color '{value}'. Expected '#RRGGBB', '#RGB', or 'none'.")
    if len(cleaned) == 4:
        cleaned = "#" + "".join(ch * 2 for ch in cleaned[1:])
    return cleaned.upper()


class SolidFill(BaseModel):
    """Solid RGB fill."""

    type: Literal["solid"] = "solid"
    color: str = "#000000"
    opacity: float = Field(default=100.0, ge=0.0, le=100.0)

    @field_validator("color")
    @classmethod
    def _validate_color(cls, value: str) -> str:
        return normalize_hex_color(value)


class GradientStop(BaseModel):
    """One color stop in a linear or radial gradient."""

    offset: float = Field(ge=0.0, le=100.0, description="Ramp point 0..100 (also accepts 0..1 when <= 1).")
    color: str
    opacity: float = Field(default=100.0, ge=0.0, le=100.0)
    mid_point: float = Field(default=50.0, ge=13.0, le=87.0)

    @field_validator("color")
    @classmethod
    def _validate_color(cls, value: str) -> str:
        normalized = normalize_hex_color(value)
        if normalized == "none":
            raise ValueError("Gradient stop color cannot be 'none'")
        return normalized


class GradientFill(BaseModel):
    """Linear or radial gradient fill."""

    type: Literal["gradient"] = "gradient"
    gradient_type: Literal["linear", "radial"] = "linear"
    angle: float = Field(default=0.0, description="Gradient angle in degrees (Illustrator convention).")
    stops: list[GradientStop] = Field(min_length=2)
    opacity: float = Field(default=100.0, ge=0.0, le=100.0)

    @model_validator(mode="after")
    def _normalize_stop_offsets(self) -> GradientFill:
        # Support 0..1 fractional offsets often emitted by LLMs by scaling to 0..100.
        if all(stop.offset <= 1.0 for stop in self.stops) and any(0.0 < stop.offset <= 1.0 for stop in self.stops):
            for stop in self.stops:
                stop.offset = round(stop.offset * 100.0, 2)
        return self


FillSpec = Annotated[SolidFill | GradientFill, Field(discriminator="type")]


class StrokeSpec(BaseModel):
    """Vector stroke styling."""

    color: str = "none"
    width: float = Field(default=0.0, ge=0.0)
    opacity: float = Field(default=100.0, ge=0.0, le=100.0)
    dash_array: list[float] = Field(default_factory=list)
    cap: Literal["butt", "round", "projecting"] = "butt"
    join: Literal["miter", "round", "bevel"] = "miter"

    @field_validator("color")
    @classmethod
    def _validate_color(cls, value: str) -> str:
        return normalize_hex_color(value)


class ArrowHeadSpec(BaseModel):
    """Vector arrowhead rendered at the start or end of a polyline/path."""

    enabled: bool = True
    size: float = Field(default=10.0, gt=0.0)
    style: Literal["filled_triangle", "open_v"] = "filled_triangle"


class ShapeItem(BaseModel):
    """High-frequency vector primitive (top-left origin bounds: [x, y, width, height])."""

    type: Literal["shape"] = "shape"
    shape_type: Literal[
        "rectangle",
        "rounded_rectangle",
        "ellipse",
        "polygon",
        "line",
        "polyline",
        "path",
    ]
    name: str | None = None
    bounds: list[float] | None = Field(default=None, min_length=4, max_length=4)
    points: list[list[float]] | None = None
    closed: bool | None = None
    corner_radius: float = Field(default=0.0, ge=0.0)
    sides: int = Field(default=6, ge=3, le=128)
    fill: FillSpec | None = None
    stroke: StrokeSpec | None = None
    opacity: float = Field(default=100.0, ge=0.0, le=100.0)
    rotation: float = Field(default=0.0, description="Clockwise rotation in degrees.")
    arrow_start: ArrowHeadSpec | None = None
    arrow_end: ArrowHeadSpec | None = None

    @model_validator(mode="after")
    def _validate_geometry(self) -> ShapeItem:
        if self.shape_type in ("rectangle", "rounded_rectangle", "ellipse"):
            if self.bounds is None:
                raise ValueError(f"shape_type '{self.shape_type}' requires bounds=[x, y, width, height]")
            if self.bounds[2] <= 0 or self.bounds[3] <= 0:
                raise ValueError(f"bounds width/height must be > 0, got {self.bounds}")
        elif self.shape_type == "polygon":
            if self.points is None and self.bounds is None:
                raise ValueError("polygon requires either points or bounds=[x, y, width, height]")
        elif self.shape_type in ("line", "polyline", "path"):
            if not self.points or len(self.points) < 2:
                raise ValueError(f"shape_type '{self.shape_type}' requires at least 2 points")
            for pt in self.points:
                if len(pt) != 2:
                    raise ValueError(f"Each point must be [x, y], got {pt}")
        return self


class TextItem(BaseModel):
    """Native Illustrator text frame (pointText or areaText)."""

    type: Literal["text"] = "text"
    name: str | None = None
    contents: str
    bounds: list[float] = Field(min_length=4, max_length=4)
    text_kind: Literal["point", "area"] = "point"
    font: str = "ArialMT"
    size: float = Field(default=18.0, gt=0.0)
    color: str = "#000000"
    alignment: Literal["left", "center", "right", "justify"] = "left"
    leading: float | None = Field(default=None, gt=0.0)
    opacity: float = Field(default=100.0, ge=0.0, le=100.0)

    @field_validator("color")
    @classmethod
    def _validate_color(cls, value: str) -> str:
        normalized = normalize_hex_color(value)
        if normalized == "none":
            raise ValueError("Text color cannot be 'none'")
        return normalized


class ImageItem(BaseModel):
    """Placed raster image reference (optional local file path)."""

    type: Literal["image"] = "image"
    name: str | None = None
    bounds: list[float] = Field(min_length=4, max_length=4)
    file_path: str | None = None
    opacity: float = Field(default=100.0, ge=0.0, le=100.0)


class GroupItem(BaseModel):
    """Recursive vector group container."""

    type: Literal["group"] = "group"
    name: str | None = None
    opacity: float = Field(default=100.0, ge=0.0, le=100.0)
    items: list[SpecItem] = Field(default_factory=list)


SpecItem = Annotated[ShapeItem | TextItem | ImageItem | GroupItem, Field(discriminator="type")]
GroupItem.model_rebuild()


class ArtboardSpec(BaseModel):
    """Single artboard specification (top-left origin width/height)."""

    name: str = "Artboard 1"
    width: float = Field(default=1920.0, gt=0.0)
    height: float = Field(default=1080.0, gt=0.0)
    x: float = 0.0
    y: float = 0.0


class DocumentSpec(BaseModel):
    """Document-level color mode and artboards."""

    name: str = "AIForge_Document"
    color_mode: Literal["RGB", "CMYK"] = "RGB"
    artboards: list[ArtboardSpec] = Field(default_factory=lambda: [ArtboardSpec()], min_length=1)


class LayerSpec(BaseModel):
    """Illustrator layer ordered bottom-to-top."""

    name: str
    visible: bool = True
    locked: bool = False
    items: list[SpecItem] = Field(default_factory=list)


class DesignSpec(BaseModel):
    """Top-level structured Illustrator reconstruction specification."""

    document: DocumentSpec = Field(default_factory=DocumentSpec)
    layers: list[LayerSpec] = Field(default_factory=list)

    def ensure_unique_names(self) -> list[dict[str, Any]]:
        """Assign deterministic, unique `item.name` to every item and return the flat registry."""
        used: set[str] = set()
        registry: list[dict[str, Any]] = []
        counter = 0

        def _slug(raw: str) -> str:
            cleaned = re.sub(r"\s+", "_", raw.strip())
            return cleaned or "item"

        def _allocate(preferred: str | None, fallback_prefix: str) -> str:
            nonlocal counter
            counter += 1
            base = _slug(preferred) if preferred and preferred.strip() else f"{fallback_prefix}_{counter:03d}"
            candidate = base
            suffix = 2
            while candidate in used:
                candidate = f"{base}__{suffix}"
                suffix += 1
            used.add(candidate)
            return candidate

        def _walk(items: list[SpecItem], layer_name: str, parent_group: str | None = None) -> None:
            for item in items:
                prefix = item.shape_type if isinstance(item, ShapeItem) else item.type
                item.name = _allocate(item.name, f"{_slug(layer_name)}_{prefix}")
                registry.append(
                    {
                        "name": item.name,
                        "type": item.type,
                        "subtype": item.shape_type if isinstance(item, ShapeItem) else None,
                        "layer": layer_name,
                        "parent_group": parent_group,
                    }
                )
                if isinstance(item, GroupItem):
                    _walk(item.items, layer_name, parent_group=item.name)

        for layer in self.layers:
            _walk(layer.items, layer.name)

        return registry

    def contains_text(self) -> bool:
        """Return True if any layer or nested group contains a TextItem."""
        def _has_text(items: list[SpecItem]) -> bool:
            for item in items:
                if isinstance(item, TextItem):
                    return True
                if isinstance(item, GroupItem) and _has_text(item.items):
                    return True
            return False

        return any(_has_text(layer.items) for layer in self.layers)
