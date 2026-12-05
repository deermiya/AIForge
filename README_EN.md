# AIForge

English | [简体中文](README.md)

An MCP (Model Context Protocol) server that lets AI clients automate Adobe Illustrator on **Windows (COM / pywin32)** and **macOS (AppleScript)**.

AIForge bridges AI agents and Adobe Illustrator with declarative `DesignSpec` structured vector rendering, editable SVG import, structural + visual closed-loop verification, raw ES3 ExtendScript execution, and **Multi-Cursor Swarm Replay** with transparent overlay and optional MP4 screen recording.

## Showcase

### Live 6-Cursor Swarm Replay in Adobe Illustrator (`replay_spec`)

![Multi-Cursor Swarm Replay in Adobe Illustrator](docs/assets/multi_cursor_replay_demo.gif)

### AI-Generated Scientific Vector Figures (`render_spec` → Illustrator Export)

**1. 5-Panel *Nature*-Style Optical–FPGA Co-Processor Figure (933 native vector objects: 3D isometric optical bench, gradient lenses, sub-photon grid, WDM comb & error-bar plot)**

![5-Panel Optical-FPGA Scientific Figure](docs/assets/nature_photonics_showcase.png)

**2. Heterogeneous FPGA Neural Signal Processing Architecture (layered modules, dataflow buses & latency benchmark)**

![Heterogeneous FPGA Architecture Figure](docs/assets/fpga_architecture_showcase.png)

## Why AIForge?

AI clients cannot control Adobe Illustrator directly. With AIForge connected, an agent can:
- Validate and render complex vector artwork in one pass via `render_spec` (supporting gradients, arrowheads, rounded rectangles, polygons, layers, and area/point text with automatic top-left to Illustrator Y-axis normalization).
- Perform closed-loop verification using `inspect_objects` (exact `bounds`, colors, fonts, contents) paired with `capture_preview` (base64 PNG).
- Import SVGs as native editable vector paths via `import_svg_as_editable`, or drop down to `execute_script` / `execute_batch` for arbitrary ES3 ExtendScript.
- Run `replay_spec` (or the standalone `aiforge-replay` CLI) to animate multiple virtual swarm cursors over a live Illustrator window while recording a full-UI MP4 video via `ffmpeg`.

## Tools (9 Core Tools)

| Tool | Description |
| --- | --- |
| `render_spec` | Validate a `DesignSpec` JSON and compile/render it via strict ES3 ExtendScript, returning a unique object-name registry |
| `replay_spec` | Replay a `DesignSpec` in paced spatial multi-cursor waves with an optional click-through overlay and MP4 recording |
| `inspect_objects` | Read back actual `bounds`, fill/stroke colors, opacity, and native text attributes for named `PageItem`s |
| `import_svg_as_editable` | Import SVG content/files into a target layer, scale/position cleanly, and ungroup into editable vector paths |
| `execute_script` | Run arbitrary ES3 ExtendScript in Illustrator with tiered timeouts, auto-focus, and overwrite/discard guardrails |
| `execute_batch` | Run multiple ExtendScript snippets in one bridge call; each result is reported individually |
| `get_session_info` | Get active platform bridge, Illustrator version, running status, and active document overview |
| `get_document_structure` | List all layers (visibility, lock state, item count) and artboards (bounds, dimensions) |
| `capture_preview` | Export the active artboard as a base64 PNG for AI visual inspection |

### Key Parameters

**`capture_preview`**

| Parameter | Default | Description |
| --- | --- | --- |
| `max_width` | `1920` | Maximum PNG width in pixels; larger artboards are scaled proportionally |

**`replay_spec`**

| Parameter | Default | Description |
| --- | --- | --- |
| `spec` / `spec_path` | — | Inline `DesignSpec` dict/JSON string, or path to a JSON file |
| `grid` | `"3x2"` | Spatial grid (`COLSxROWS`) partitioning items across cursors |
| `num_cursors` | `cols * rows` | Number of virtual swarm cursors |
| `wave_delay_ms` | `350` | Delay between spatial waves in milliseconds |
| `region` | Auto-fitted to artboard | Optional `[x, y, width, height]` overlay cursor region |
| `enable_overlay` | `True` | Show the click-through transparent multi-cursor overlay on Windows |
| `record_path` | `None` | Optional MP4 output path (requires `ffmpeg`; captures the full Illustrator window) |
| `overwrite_recording` | `False` | Allow overwriting an existing MP4 file |

## Prompts

| Prompt | Description |
| --- | --- |
| `ai-image-analyzer` | Guides the AI client (using Vision) to analyze a reference graphic or scientific diagram and output a `DesignSpec` JSON executable via `render_spec` or `replay_spec` |

Prompts under `aiforge/prompts/` are discovered and registered automatically on startup in Claude Desktop, Cursor, and Antigravity.

## Requirements

- **OS**: Windows (COM via `pywin32`) or macOS (`osascript`)
- **Python**: 3.10 – 3.14
- **Host App**: Adobe Illustrator installed
- **Optional (MP4 recording)**: `ffmpeg` in `PATH` (on Windows: `winget install Gyan.FFmpeg`)

## Installation & Handover

### Windows One-Click Setup (Recommended for End Users)

Double-click [`setup.bat`](setup.bat) at the repository root:
1. Detects `uv` or `python`, creates `.venv`, and installs AIForge in editable mode;
2. Checks whether `ffmpeg` is present for MP4 recording;
3. Prints a ready-to-paste `mcp_config.json` snippet using the absolute `.venv\Scripts\aiforge.exe` path so no manual `PATH` edits are needed.

### Manual Install

```powershell
pip install -e .
```

Or with `uv`:

```powershell
uv venv
uv pip install -e .
```

## MCP Client Configuration

Add AIForge to your MCP client config (Claude Desktop, Cursor, or Antigravity `mcp_config.json`):

```json
{
  "mcpServers": {
    "aiforge": {
      "command": "D:\\path\\to\\AIForge\\.venv\\Scripts\\aiforge.exe"
    }
  }
}
```

If `aiforge` is on your `PATH`, you can simply set `"command": "aiforge"` (see [`claude_desktop_config.example.json`](claude_desktop_config.example.json)).

## Standalone Replay CLI (`aiforge-replay`)

You can also run multi-cursor replay and screen recording directly from an interactive desktop terminal:

```powershell
aiforge-replay output\sci_fpga_architecture_spec.json --grid 3x2 --cursors 6 --delay 350 --record output\sci_replay.mp4 --overwrite
```

Supported flags: `--grid`, `--cursors`, `--delay`, `--region`, `--record-region`, `--record`, `--overwrite`, `--no-overlay`.

## Architecture

```
AI Client (Claude Desktop / Cursor / Antigravity)
  └─> MCP stdio server (aiforge, 9 Tools + Prompts)
        ├─> Platform Bridge (WinCOMBridge / MacOSAScriptBridge + ES3 Guardrails)
        │     └─> Adobe Illustrator (ExtendScript)
        └─> Swarm Replay Runner (SpatialChunkPlanner + MultiCursorOverlay + FFmpegRecorder)
              └─> Paced Waves + Click-Through Cursors + Full-Window MP4 Capture
```

## Example

Ask the AI client:

```text
Use render_spec to create a scientific architecture figure in Illustrator,
verify layout with inspect_objects and capture_preview,
then replay it with 3x2 swarm cursors and record output/demo.mp4 via replay_spec.
```

## Development

```powershell
uv venv
uv pip install -e . pytest ruff
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe check_prompts.py
```

## Version History

### v0.3.0
- Added cross-platform bridge abstraction (`WinCOMBridge` + `MacOSAScriptBridge`), tiered timeouts (`normal` 30s / `heavy` 120s), and overwrite/discard guardrails.
- Added declarative `DesignSpec` schema and strict ES3 compiler (`render_spec`, `inspect_objects`, `import_svg_as_editable`) with UTF-8 BOM + ASCII `\uXXXX` escaping for reliable CJK and mathematical Unicode rendering.
- Added multi-cursor swarm replay and MP4 recording (`replay_spec` MCP tool + `aiforge-replay` CLI) with Per-Monitor DPI awareness, decoupled full-window capture vs. artboard-fitted cursor overlay, and [`setup.bat`](setup.bat).

### v0.2.0
- Added automatic prompt discovery under `aiforge/prompts/` and the `ai-image-analyzer` prompt template.

### v0.1.0
- Initial release exposing 5 core tools (`execute_script`, `execute_batch`, `get_session_info`, `get_document_structure`, `capture_preview`).
