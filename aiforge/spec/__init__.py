"""Structured vector specification models, coordinate transforms, and ES3 JSX renderer."""

from aiforge.spec.coords import ArtboardTransform, normalize_spec_payload
from aiforge.spec.models import (
    ArrowHeadSpec,
    ArtboardSpec,
    DesignSpec,
    DocumentSpec,
    FillSpec,
    GradientFill,
    GradientStop,
    GroupItem,
    ImageItem,
    LayerSpec,
    ShapeItem,
    SolidFill,
    SpecItem,
    StrokeSpec,
    TextItem,
    normalize_hex_color,
)
from aiforge.spec.renderer import compile_render_jsx

__all__ = [
    "ArrowHeadSpec",
    "ArtboardSpec",
    "ArtboardTransform",
    "DesignSpec",
    "DocumentSpec",
    "FillSpec",
    "GradientFill",
    "GradientStop",
    "GroupItem",
    "ImageItem",
    "LayerSpec",
    "ShapeItem",
    "SolidFill",
    "SpecItem",
    "StrokeSpec",
    "TextItem",
    "compile_render_jsx",
    "normalize_hex_color",
    "normalize_spec_payload",
]
