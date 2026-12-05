"""Built-in ES3-compatible ExtendScript renderer for DesignSpec."""

from __future__ import annotations

import json
from typing import Any

from aiforge.bridges.base import EXTENDSCRIPT_JSON_STRINGIFY
from aiforge.spec.coords import normalize_spec_payload
from aiforge.spec.models import DesignSpec

# Strictly ES3-compatible ExtendScript renderer:
# - No let/const, no arrow functions, no Array.prototype.forEach/map, no native JSON.
# - Always normalizes top-left canvas (x, y) against active artboardRect [abLeft, abTop, abRight, abBottom].
# - Enforces writing unique item.name on every created PageItem for inspect_objects round-tripping.
_ES3_RENDERER_BODY = r"""
(function() {
    var SPEC = __SPEC_JSON__;
    var CREATE_DOC = __CREATE_DOC__;
    var ARTBOARD_INDEX = __ARTBOARD_INDEX__;
    var warnings = [];
    var rendered = [];

    function _hexToRGB(hex) {
        var c = new RGBColor();
        var clean = String(hex).replace("#", "");
        if (clean.length === 3) {
            clean = clean.charAt(0) + clean.charAt(0) + clean.charAt(1) + clean.charAt(1) + clean.charAt(2) + clean.charAt(2);
        }
        c.red = parseInt(clean.substring(0, 2), 16) || 0;
        c.green = parseInt(clean.substring(2, 4), 16) || 0;
        c.blue = parseInt(clean.substring(4, 6), 16) || 0;
        return c;
    }

    function _getOrCreateLayer(doc, layerDef) {
        for (var i = 0; i < doc.layers.length; i++) {
            if (doc.layers[i].name === layerDef.name) {
                doc.layers[i].locked = false;
                return doc.layers[i];
            }
        }
        var lyr = doc.layers.add();
        lyr.name = layerDef.name;
        return lyr;
    }

    function _buildGradientColor(doc, gradDef, itemName) {
        var grad = doc.gradients.add();
        try {
            grad.name = "af_g_" + doc.gradients.length + "_" + Math.floor(Math.random() * 1000);
        } catch (_gn) {
            // Keep Illustrator's auto-generated gradient name if rename fails
        }
        grad.type = (gradDef.gradient_type === "radial") ? GradientType.RADIAL : GradientType.LINEAR;

        var stops = gradDef.stops;
        while (grad.gradientStops.length < stops.length) {
            grad.gradientStops.add();
        }
        while (grad.gradientStops.length > stops.length) {
            grad.gradientStops[grad.gradientStops.length - 1].remove();
        }
        for (var i = 0; i < stops.length; i++) {
            var gs = grad.gradientStops[i];
            gs.rampPoint = stops[i].offset;
            gs.midPoint = stops[i].mid_point || 50;
            gs.color = _hexToRGB(stops[i].color);
            gs.opacity = (typeof stops[i].opacity === "number") ? stops[i].opacity : 100;
        }
        var gc = new GradientColor();
        gc.gradient = grad;
        return gc;
    }

    function _applyFillAndStroke(doc, pathItem, item) {
        if (item.fill && item.fill.type === "solid" && item.fill.color !== "none") {
            pathItem.filled = true;
            pathItem.fillColor = _hexToRGB(item.fill.color);
        } else if (item.fill && item.fill.type === "gradient") {
            pathItem.filled = true;
            pathItem.fillColor = _buildGradientColor(doc, item.fill, item.name);
            if (typeof item.fill.angle === "number" && item.fill.angle !== 0) {
                try {
                    pathItem.rotate(item.fill.angle, false, false, true, false, Transformation.CENTER);
                } catch (_ge) {
                    warnings.push("Gradient angle rotation skipped for " + item.name);
                }
            }
        } else {
            pathItem.filled = false;
        }

        if (item.stroke && item.stroke.color && item.stroke.color !== "none" && item.stroke.width > 0) {
            pathItem.stroked = true;
            pathItem.strokeColor = _hexToRGB(item.stroke.color);
            pathItem.strokeWidth = item.stroke.width;
            if (item.stroke.dash_array && item.stroke.dash_array.length > 0) {
                pathItem.strokeDashes = item.stroke.dash_array;
            }
            if (item.stroke.cap === "round") pathItem.strokeCap = StrokeCap.ROUNDENDCAP;
            else if (item.stroke.cap === "projecting") pathItem.strokeCap = StrokeCap.PROJECTINGENDCAP;
            else pathItem.strokeCap = StrokeCap.BUTTENDCAP;

            if (item.stroke.join === "round") pathItem.strokeJoin = StrokeJoin.ROUNDENDJOIN;
            else if (item.stroke.join === "bevel") pathItem.strokeJoin = StrokeJoin.BEVELENDJOIN;
            else pathItem.strokeJoin = StrokeJoin.MITERENDJOIN;
        } else {
            pathItem.stroked = false;
        }

        if (typeof item.opacity === "number") {
            pathItem.opacity = item.opacity;
        }
    }

    function _drawArrowHead(container, tipPt, fromPt, arrowSpec, colorHex, strokeWidth, baseName, suffix) {
        var dx = tipPt[0] - fromPt[0];
        var dy = tipPt[1] - fromPt[1];
        var len = Math.sqrt(dx * dx + dy * dy);
        if (len < 0.0001) return null;
        var ux = dx / len;
        var uy = dy / len;
        var sz = arrowSpec.size || 10;
        var halfW = sz * 0.45;
        var bx = tipPt[0] - ux * sz;
        var by = tipPt[1] - uy * sz;
        var pLeft = [bx - uy * halfW, by + ux * halfW];
        var pRight = [bx + uy * halfW, by - ux * halfW];

        var head = container.pathItems.add();
        head.name = baseName + "__arrow_" + suffix;
        if (arrowSpec.style === "open_v") {
            head.setEntirePath([pLeft, tipPt, pRight]);
            head.closed = false;
            head.filled = false;
            head.stroked = true;
            head.strokeColor = _hexToRGB(colorHex);
            head.strokeWidth = strokeWidth > 0 ? strokeWidth : 1.5;
        } else {
            head.setEntirePath([pLeft, tipPt, pRight]);
            head.closed = true;
            head.filled = true;
            head.fillColor = _hexToRGB(colorHex);
            head.stroked = false;
        }
        return head;
    }

    // 1. Document & Artboard setup
    var doc;
    var abSpec = SPEC.document.artboards[0];
    if (CREATE_DOC || app.documents.length === 0) {
        var colorSpace = (SPEC.document.color_mode === "CMYK")
            ? DocumentColorSpace.CMYK
            : DocumentColorSpace.RGB;
        doc = app.documents.add(colorSpace, abSpec.width, abSpec.height);
        if (doc.artboards.length > 0 && abSpec.name) {
            doc.artboards[0].name = abSpec.name;
        }
        ARTBOARD_INDEX = 0;
        try {
            app.executeMenuCommand("fitall");
            if (doc.views.length > 0) {
                var initRect = doc.artboards[0].artboardRect;
                doc.views[0].centerPoint = [(initRect[0] + initRect[2]) / 2, (initRect[1] + initRect[3]) / 2];
                doc.views[0].zoom = doc.views[0].zoom * 0.88;
            }
        } catch (_vf) {
            // Non-fatal if viewport zoom adjustment is unavailable
        }
    } else {
        doc = app.activeDocument;
        if (ARTBOARD_INDEX < 0 || ARTBOARD_INDEX >= doc.artboards.length) {
            ARTBOARD_INDEX = doc.artboards.getActiveArtboardIndex();
        }
    }

    var abRect = doc.artboards[ARTBOARD_INDEX].artboardRect;
    var abLeft = abRect[0];
    var abTop = abRect[1];

    function _toPoint(pt) {
        return [abLeft + pt[0], abTop - pt[1]];
    }

    function _renderItem(container, item, layerName) {
        var created = null;
        if (item.type === "shape") {
            var st = item.shape_type;
            if (st === "rectangle") {
                var b = item.bounds;
                created = container.pathItems.rectangle(abTop - b[1], abLeft + b[0], b[2], b[3]);
                _applyFillAndStroke(doc, created, item);
            } else if (st === "rounded_rectangle") {
                var rb = item.bounds;
                var rad = item.corner_radius || 0;
                created = container.pathItems.roundedRectangle(abTop - rb[1], abLeft + rb[0], rb[2], rb[3], rad, rad);
                _applyFillAndStroke(doc, created, item);
            } else if (st === "ellipse") {
                var eb = item.bounds;
                created = container.pathItems.ellipse(abTop - eb[1], abLeft + eb[0], eb[2], eb[3]);
                _applyFillAndStroke(doc, created, item);
            } else if (st === "polygon") {
                if (item.points && item.points.length >= 3) {
                    created = container.pathItems.add();
                    var polyPts = [];
                    for (var pi = 0; pi < item.points.length; pi++) {
                        polyPts.push(_toPoint(item.points[pi]));
                    }
                    created.setEntirePath(polyPts);
                    created.closed = true;
                } else {
                    var pb = item.bounds;
                    var cx = abLeft + pb[0] + pb[2] / 2;
                    var cy = abTop - pb[1] - pb[3] / 2;
                    var radius = Math.min(pb[2], pb[3]) / 2;
                    created = container.pathItems.polygon(cx, cy, radius, item.sides || 6);
                }
                _applyFillAndStroke(doc, created, item);
            } else if (st === "line" || st === "polyline" || st === "path") {
                var pts = [];
                for (var k = 0; k < item.points.length; k++) {
                    pts.push(_toPoint(item.points[k]));
                }
                var hasArrow = (item.arrow_start && item.arrow_start.enabled) || (item.arrow_end && item.arrow_end.enabled);
                var targetContainer = container;
                if (hasArrow) {
                    var arrowGroup = container.groupItems.add();
                    arrowGroup.name = item.name;
                    targetContainer = arrowGroup;
                }
                var linePath = targetContainer.pathItems.add();
                linePath.setEntirePath(pts);
                linePath.closed = Boolean(item.closed);
                _applyFillAndStroke(doc, linePath, item);
                if (hasArrow) {
                    linePath.name = item.name + "__shaft";
                    var arrowColor = (item.stroke && item.stroke.color && item.stroke.color !== "none")
                        ? item.stroke.color : "#000000";
                    var sw = (item.stroke && item.stroke.width) ? item.stroke.width : 1.5;
                    if (item.arrow_end && item.arrow_end.enabled && pts.length >= 2) {
                        _drawArrowHead(targetContainer, pts[pts.length - 1], pts[pts.length - 2], item.arrow_end, arrowColor, sw, item.name, "end");
                    }
                    if (item.arrow_start && item.arrow_start.enabled && pts.length >= 2) {
                        _drawArrowHead(targetContainer, pts[0], pts[1], item.arrow_start, arrowColor, sw, item.name, "start");
                    }
                    created = targetContainer;
                } else {
                    created = linePath;
                }
            }

            if (created) {
                created.name = item.name;
                if (typeof item.rotation === "number" && item.rotation !== 0) {
                    created.rotate(-item.rotation, true, true, true, true, Transformation.CENTER);
                }
            }
        } else if (item.type === "text") {
            var tb = item.bounds;
            var tf;
            if (item.text_kind === "area") {
                var areaRect = container.pathItems.rectangle(abTop - tb[1], abLeft + tb[0], tb[2], tb[3]);
                tf = container.textFrames.areaText(areaRect);
            } else {
                tf = container.textFrames.pointText([abLeft + tb[0], abTop - tb[1] - (item.size * 0.85)]);
            }
            tf.contents = item.contents;
            tf.name = item.name;
            var ca = tf.textRange.characterAttributes;
            ca.size = item.size;
            ca.fillColor = _hexToRGB(item.color);
            if (item.font) {
                try {
                    ca.textFont = app.textFonts.getByName(item.font);
                } catch (_fe) {
                    warnings.push("Font not installed: " + item.font + " (item: " + item.name + ")");
                }
            }
            if (typeof item.leading === "number" && item.leading > 0) {
                ca.autoLeading = false;
                ca.leading = item.leading;
            }
            var pa = tf.textRange.paragraphAttributes;
            if (item.alignment === "center") pa.justification = Justification.CENTER;
            else if (item.alignment === "right") pa.justification = Justification.RIGHT;
            else if (item.alignment === "justify") pa.justification = Justification.FULLJUSTIFYLASTLINELEFT;
            else pa.justification = Justification.LEFT;
            if (typeof item.opacity === "number") {
                tf.opacity = item.opacity;
            }
            created = tf;
        } else if (item.type === "image") {
            if (item.file_path) {
                var imgFile = new File(item.file_path);
                if (imgFile.exists) {
                    var placed = container.placedItems.add();
                    placed.file = imgFile;
                    placed.left = abLeft + item.bounds[0];
                    placed.top = abTop - item.bounds[1];
                    placed.width = item.bounds[2];
                    placed.height = item.bounds[3];
                    placed.opacity = item.opacity;
                    placed.name = item.name;
                    created = placed;
                } else {
                    warnings.push("Image file not found: " + item.file_path + " (item: " + item.name + ")");
                }
            } else {
                warnings.push("Image placeholder skipped (no file_path): " + item.name);
            }
        } else if (item.type === "group") {
            var grp = container.groupItems.add();
            grp.name = item.name;
            for (var gi = 0; gi < item.items.length; gi++) {
                _renderItem(grp, item.items[gi], layerName);
            }
            if (typeof item.opacity === "number") {
                grp.opacity = item.opacity;
            }
            created = grp;
        }

        if (created) {
            rendered.push({name: item.name, type: item.type, layer: layerName});
        }
        return created;
    }

    // 2. Render layers bottom-to-top
    var defaultLayerName = (CREATE_DOC && doc.layers.length === 1) ? doc.layers[0].name : null;
    for (var li = 0; li < SPEC.layers.length; li++) {
        var ldef = SPEC.layers[li];
        var lyr;
        if (li === 0 && defaultLayerName !== null && doc.layers.length === 1 && doc.layers[0].pageItems.length === 0) {
            lyr = doc.layers[0];
            lyr.name = ldef.name;
        } else {
            lyr = _getOrCreateLayer(doc, ldef);
        }
        for (var ii = 0; ii < ldef.items.length; ii++) {
            _renderItem(lyr, ldef.items[ii], ldef.name);
        }
        lyr.visible = Boolean(ldef.visible);
        lyr.locked = Boolean(ldef.locked);
    }

    app.redraw();

    return _aiforgeStringify({
        rendered_count: rendered.length,
        rendered: rendered,
        warnings: warnings,
        artboard: {
            index: ARTBOARD_INDEX,
            bounds: [abRect[0], abRect[1], abRect[2], abRect[3]],
            width: Math.abs(abRect[2] - abRect[0]),
            height: Math.abs(abRect[1] - abRect[3])
        }
    });
})();
"""


def compile_render_jsx(
    spec: DesignSpec,
    *,
    create_document: bool = True,
    artboard_index: int = 0,
) -> tuple[str, list[dict[str, Any]]]:
    """Compile a validated DesignSpec into an ES3 ExtendScript string and object registry."""
    payload, registry = normalize_spec_payload(spec)
    spec_json = json.dumps(payload, ensure_ascii=True)
    script = (
        EXTENDSCRIPT_JSON_STRINGIFY
        + "\n"
        + _ES3_RENDERER_BODY.replace("__SPEC_JSON__", spec_json)
        .replace("__CREATE_DOC__", "true" if create_document else "false")
        .replace("__ARTBOARD_INDEX__", str(int(artboard_index)))
    )
    return script, registry
