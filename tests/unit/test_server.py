"""Unit tests for AIForge v0.3.0 core registry, bridges, spec, tools, and replay (no Illustrator required)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from aiforge.bridges import (
    EXTENDSCRIPT_JSON_STRINGIFY,
    GuardrailError,
    IllustratorBridge,
    MacOSAScriptBridge,
    TimeoutTier,
    WinCOMBridge,
    check_script_guardrails,
    create_bridge,
    guard_output_path,
    js_escape_string,
    needs_foreground_focus,
    reset_bridge,
    resolve_timeout,
    set_bridge,
)
from aiforge.replay import ReplayRunner, SpatialChunkPlanner
from aiforge.spec import ArtboardTransform, DesignSpec, compile_render_jsx


class MockMCP:
    """Minimal FastMCP-compatible test double."""

    def __init__(self) -> None:
        self.tools: dict[str, dict[str, Any]] = {}
        self.prompts: dict[str, dict[str, Any]] = {}

    def tool(self, name: str, description: str):
        def decorator(func):
            self.tools[name] = {"func": func, "description": description}
            return func

        return decorator

    def prompt(self, name: str, description: str):
        def decorator(func):
            self.prompts[name] = {"func": func, "description": description}
            return func

        return decorator


class FakeBridge(IllustratorBridge):
    """In-memory test double for IllustratorBridge."""

    platform_name = "test"

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.next_result: Any = None
        self.active_doc = True

    def run_jsx(
        self,
        script: str,
        *,
        timeout: float | None = None,
        tier: TimeoutTier | str = TimeoutTier.NORMAL,
        auto_focus: bool = True,
        allow_overwrite: bool = False,
        allow_discard_unsaved: bool = False,
    ) -> Any:
        check_script_guardrails(
            script,
            allow_overwrite=allow_overwrite,
            allow_discard_unsaved=allow_discard_unsaved,
        )
        self.calls.append(
            {
                "script": script,
                "timeout": timeout,
                "tier": tier,
                "auto_focus": auto_focus,
                "allow_overwrite": allow_overwrite,
                "allow_discard_unsaved": allow_discard_unsaved,
            }
        )
        if callable(self.next_result):
            return self.next_result(script)
        return self.next_result

    def focus_window(self) -> bool:
        return True

    def get_version(self) -> str:
        return "29.0"

    def is_running(self) -> bool:
        return True

    def has_active_document(self) -> bool:
        return self.active_doc


def _sample_spec_dict() -> dict[str, Any]:
    return {
        "document": {
            "name": "Poster",
            "color_mode": "RGB",
            "artboards": [{"name": "Main", "width": 1000, "height": 800, "x": 0, "y": 0}],
        },
        "layers": [
            {
                "name": "Background",
                "items": [
                    {
                        "type": "shape",
                        "shape_type": "rectangle",
                        "name": "bg_rect",
                        "bounds": [0, 0, 1000, 800],
                        "fill": {
                            "type": "gradient",
                            "gradient_type": "linear",
                            "angle": -45,
                            "stops": [
                                {"offset": 0, "color": "#0f172a"},
                                {"offset": 100, "color": "#1e293b"},
                            ],
                        },
                    }
                ],
            },
            {
                "name": "Content",
                "items": [
                    {
                        "type": "shape",
                        "shape_type": "rounded_rectangle",
                        "name": "card",
                        "bounds": [50, 50, 300, 200],
                        "corner_radius": 16,
                        "fill": {"type": "solid", "color": "#fff"},
                        "stroke": {"color": "#38bdf8", "width": 2},
                    },
                    {
                        "type": "shape",
                        "shape_type": "polyline",
                        "name": "connector",
                        "points": [[350, 150], [600, 150]],
                        "stroke": {"color": "#38bdf8", "width": 3},
                        "arrow_end": {"enabled": True, "size": 12, "style": "filled_triangle"},
                    },
                    {
                        "type": "text",
                        "name": "card",  # intentional duplicate to verify unique registry deduplication
                        "contents": "Hello AIForge",
                        "bounds": [70, 80, 260, 40],
                        "font": "ArialMT",
                        "size": 24,
                        "color": "#000",
                        "alignment": "center",
                    },
                ],
            },
        ],
    }


def test_discover_nine_core_tools():
    """v0.3.0+ registers exactly 9 MCP tools including replay_spec."""
    from aiforge.registry import discover_and_register_tools

    mcp = MockMCP()
    tools = set(discover_and_register_tools(mcp))
    assert tools == {
        "execute_script",
        "execute_batch",
        "get_session_info",
        "get_document_structure",
        "inspect_objects",
        "capture_preview",
        "render_spec",
        "import_svg_as_editable",
        "replay_spec",
    }


def test_js_escape_and_es3_polyfill():
    assert js_escape_string('C:\\work\\"draft"\n') == 'C:\\\\work\\\\\\"draft\\"\\n'
    assert "function _aiforgeStringify" in EXTENDSCRIPT_JSON_STRINGIFY
    assert "JSON.stringify" not in EXTENDSCRIPT_JSON_STRINGIFY


def test_bridge_factory_platform_routing():
    assert isinstance(create_bridge("win32"), WinCOMBridge)
    assert isinstance(create_bridge("darwin"), MacOSAScriptBridge)


def test_tiered_timeouts(monkeypatch):
    monkeypatch.delenv("AIFORGE_TIMEOUT_NORMAL", raising=False)
    monkeypatch.delenv("AIFORGE_TIMEOUT_HEAVY", raising=False)
    assert resolve_timeout(TimeoutTier.NORMAL) == 30.0
    assert resolve_timeout(TimeoutTier.HEAVY) == 120.0
    monkeypatch.setenv("AIFORGE_TIMEOUT_HEAVY", "240")
    assert resolve_timeout(TimeoutTier.HEAVY) == 240.0


def test_foreground_detection_and_guardrails(tmp_path: Path):
    assert needs_foreground_focus("doc.textFrames.add();") is True
    assert needs_foreground_focus("app.executeMenuCommand('ungroup');") is True
    assert needs_foreground_focus("doc.pathItems.rectangle(0, 0, 100, 100);") is False

    with pytest.raises(GuardrailError):
        check_script_guardrails("doc.close(SaveOptions.DONOTSAVECHANGES);")
    check_script_guardrails("doc.close(SaveOptions.DONOTSAVECHANGES);", allow_discard_unsaved=True)

    existing = tmp_path / "out.ai"
    existing.write_text("existing", encoding="utf-8")
    with pytest.raises(GuardrailError):
        guard_output_path(existing, overwrite=False)
    assert guard_output_path(existing, overwrite=True) == existing


def test_coordinate_normalization_roundtrip():
    tf = ArtboardTransform.from_dimensions(width=1920, height=1080)
    assert tf.to_ai_point(100, 200) == [100.0, 880.0]
    rect = tf.to_ai_rect([100, 200, 300, 400])
    assert rect == {"left": 100.0, "top": 880.0, "width": 300.0, "height": 400.0}
    # Geometric bounds [left, top, right, bottom] back to top-left [x, y, w, h]
    assert tf.from_ai_geometric_bounds([100.0, 880.0, 400.0, 480.0]) == [100.0, 200.0, 300.0, 400.0]


def test_spec_unique_registry_and_es3_compilation():
    spec = DesignSpec.model_validate(_sample_spec_dict())
    assert spec.contains_text() is True
    script, registry = compile_render_jsx(spec, create_document=True)

    names = [r["name"] for r in registry]
    assert len(names) == len(set(names))
    assert "card" in names and "card__2" in names
    assert "let " not in script
    assert "const " not in script
    assert "=>" not in script
    assert "roundedRectangle" in script
    assert "_drawArrowHead" in script


def test_render_spec_and_inspect_objects_tools():
    from aiforge.tools import inspect_tools, render_tools

    fake = FakeBridge()
    set_bridge(fake)
    try:
        mcp = MockMCP()
        render_tools.register(mcp)
        inspect_tools.register(mcp)

        fake.next_result = json.dumps(
            {
                "rendered_count": 4,
                "rendered": [],
                "warnings": [],
                "artboard": {"index": 0, "bounds": [0, 800, 1000, 0], "width": 1000, "height": 800},
            }
        )
        res = mcp.tools["render_spec"]["func"](spec=_sample_spec_dict())
        assert res["success"] is True
        assert res["rendered_count"] == 4
        assert "card__2" in res["object_names"]
        assert fake.calls[-1]["tier"] is TimeoutTier.HEAVY
        assert fake.calls[-1]["auto_focus"] is True

        fake.next_result = json.dumps(
            {
                "artboard_index": 0,
                "matched_count": 1,
                "objects": [{"name": "card", "typename": "PathItem", "bounds": [50, 50, 300, 200]}],
                "missing": [],
            }
        )
        insp = mcp.tools["inspect_objects"]["func"](names=["card"])
        assert insp["success"] is True
        assert insp["matched_count"] == 1
        assert insp["objects"][0]["name"] == "card"
    finally:
        reset_bridge()


def test_import_svg_as_editable_tool():
    from aiforge.tools import svg_tools

    fake = FakeBridge()
    set_bridge(fake)
    try:
        mcp = MockMCP()
        svg_tools.register(mcp)
        fake.next_result = json.dumps(
            {"imported_count": 2, "layer": "Icons", "object_names": ["logo_1", "logo_2"]}
        )
        res = mcp.tools["import_svg_as_editable"]["func"](
            svg_content='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/></svg>',
            target_layer="Icons",
            x=100,
            y=120,
            width=64,
            name_prefix="logo",
            ungroup=True,
        )
        assert res["success"] is True
        assert res["imported_count"] == 2
        assert fake.calls[-1]["allow_discard_unsaved"] is True
    finally:
        reset_bridge()


def test_spatial_chunk_planner_and_headless_replay():
    spec = DesignSpec.model_validate(_sample_spec_dict())
    planner = SpatialChunkPlanner(cols=2, rows=2, num_cursors=4)
    waves = planner.plan(spec)
    assert len(waves) >= 2

    fake = FakeBridge()
    fake.next_result = json.dumps({"rendered_count": 1, "rendered": [], "warnings": []})
    runner = ReplayRunner(
        spec,
        bridge=fake,
        grid=(2, 2),
        wave_delay_ms=0,
        enable_overlay=False,
    )
    summary = runner.run()
    assert summary["success"] is True
    assert summary["waves_executed"] == len(waves)
    assert len(fake.calls) == len(waves)


def test_ffmpeg_recorder_command_and_clean_mp4_moov(tmp_path: Path, monkeypatch):
    import shutil
    import subprocess
    import time

    from aiforge.replay.recorder import FFmpegRecorder

    out_mp4 = tmp_path / "test_replay.mp4"
    recorder = FFmpegRecorder(out_mp4, region=(10, 20, 641, 481), fps=30, overwrite=True)
    cmd = recorder.build_command()
    assert "-nostats" in cmd
    assert "-loglevel" in cmd and "warning" in cmd
    assert "-movflags" in cmd and "+faststart" in cmd
    if "-video_size" in cmd:
        assert cmd[cmd.index("-video_size") + 1] == "640x480"

    ffmpeg_bin = shutil.which("ffmpeg")
    ffprobe_bin = shutil.which("ffprobe")
    if ffmpeg_bin is None or ffprobe_bin is None:
        return

    synthetic_cmd = [
        ffmpeg_bin,
        "-y",
        "-nostats",
        "-loglevel",
        "warning",
        "-f",
        "lavfi",
        "-i",
        "testsrc=duration=5:size=320x240:rate=30",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(out_mp4),
    ]
    monkeypatch.setattr(recorder, "build_command", lambda: synthetic_cmd)
    recorder.start()
    time.sleep(1.2)
    recorder.stop()

    assert out_mp4.is_file()
    assert out_mp4.stat().st_size > 0
    probe = subprocess.run(
        [ffprobe_bin, "-v", "error", "-show_entries", "format=duration:stream=codec_name", str(out_mp4)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "codec_name=h264" in probe.stdout


def test_replay_spec_mcp_tool(tmp_path: Path, monkeypatch):
    import subprocess

    from aiforge.tools import replay_tools

    fake = FakeBridge()
    set_bridge(fake)
    try:
        mcp = MockMCP()
        replay_tools.register(mcp)
        fn = mcp.tools["replay_spec"]["func"]

        # 1. Missing both spec and spec_path
        err_missing = fn()
        assert err_missing["success"] is False

        # 2. Overwrite guardrail when record_path already exists
        existing_mp4 = tmp_path / "existing.mp4"
        existing_mp4.write_bytes(b"old")
        err_guard = fn(spec=_sample_spec_dict(), record_path=str(existing_mp4), overwrite_recording=False)
        assert err_guard["success"] is False
        assert "Refusing to overwrite" in err_guard["error"]

        # 3. In-process headless execution with FakeBridge (inline spec + spec_path)
        fake.next_result = json.dumps({"rendered_count": 1, "rendered": [], "warnings": []})
        res_inline = fn(spec=_sample_spec_dict(), grid="2x2", wave_delay_ms=0, enable_overlay=False)
        assert res_inline["success"] is True
        assert res_inline["waves_executed"] >= 2

        spec_file = tmp_path / "spec.json"
        spec_file.write_text(json.dumps(_sample_spec_dict()), encoding="utf-8")
        res_file = fn(spec_path=str(spec_file), grid="2x2", wave_delay_ms=0, enable_overlay=False)
        assert res_file["success"] is True

        # 4. Subprocess delegation path when platform_name != "test" and overlay/record enabled
        captured_cmds: list[list[str]] = []

        def _fake_subproc_run(cmd, **kwargs):
            assert kwargs.get("stdin") is subprocess.DEVNULL
            captured_cmds.append(cmd)
            return subprocess.CompletedProcess(
                cmd,
                0,
                stdout=json.dumps({"success": True, "waves_executed": 3, "rendered_count": 5, "warnings": []}),
                stderr="",
            )

        fake.platform_name = "windows"
        monkeypatch.setattr(subprocess, "run", _fake_subproc_run)
        out_mp4 = tmp_path / "sub_replay.mp4"
        res_sub = fn(
            spec_path=str(spec_file),
            grid="3x2",
            num_cursors=6,
            wave_delay_ms=250,
            enable_overlay=True,
            record_path=str(out_mp4),
            overwrite_recording=True,
        )
        assert res_sub["success"] is True
        assert res_sub["record_path"] == str(out_mp4)
        assert len(captured_cmds) == 1
        cmd = captured_cmds[0]
        assert "aiforge.replay.cli" in cmd
        assert "--grid" in cmd and "3x2" in cmd
        assert "--cursors" in cmd and "6" in cmd
        assert "--delay" in cmd and "250" in cmd
        assert "--record" in cmd and str(out_mp4) in cmd
        assert "--overwrite" in cmd
    finally:
        reset_bridge()


def test_decoupled_record_region_and_artboard_aspect_fit():
    from aiforge.replay import detect_illustrator_canvas_region

    spec = DesignSpec.model_validate(_sample_spec_dict())
    fake = FakeBridge()
    runner = ReplayRunner(
        spec,
        bridge=fake,
        region=(200, 180, 1600, 960),
        record_region=(0, 0, 2560, 1400),
        enable_overlay=False,
    )
    assert runner.region == (200, 180, 1600, 960)
    assert runner.record_region == (0, 0, 2560, 1400)

    fitted = detect_illustrator_canvas_region(
        fallback=(100, 100, 2000, 1200),
        artboard_aspect=1600.0 / 960.0,
        fit_scale=0.87,
    )
    assert fitted[2] % 2 == 0 and fitted[3] % 2 == 0
    assert abs((fitted[2] / fitted[3]) - (1600.0 / 960.0)) < 0.05


def test_spec_unicode_ascii_escaping():
    spec_dict = _sample_spec_dict()
    spec_dict["layers"][1]["items"][2]["contents"] = "科研配图 y = Σ w_k x_k, ε << 1, √(Nε)"
    spec = DesignSpec.model_validate(spec_dict)
    script, _ = compile_render_jsx(spec, create_document=True)
    assert script.isascii() is True
    assert "\\u03a3" in script
    assert "\\u03b5" in script
    assert "\\u221a" in script
