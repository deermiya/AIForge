"""CLI entry point for standalone multi-cursor replay mode (`aiforge-replay`)."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from loguru import logger

from aiforge.bridges import get_bridge
from aiforge.replay.overlay import detect_illustrator_canvas_region, detect_illustrator_window_region
from aiforge.replay.runner import ReplayRunner
from aiforge.spec import DesignSpec

_PROJECT_DIR = Path(__file__).resolve().parent.parent.parent


def _parse_grid(raw: str) -> tuple[int, int]:
    parts = raw.lower().split("x")
    if len(parts) != 2:
        raise argparse.ArgumentTypeError("Grid must be in COLSxROWS format, e.g. 2x2 or 3x2")
    return int(parts[0]), int(parts[1])


def _parse_region(raw: str) -> tuple[int, int, int, int]:
    parts = [int(p.strip()) for p in raw.split(",")]
    if len(parts) != 4:
        raise argparse.ArgumentTypeError("Region must be x,y,width,height, e.g. 120,120,1280,720")
    return parts[0], parts[1], parts[2], parts[3]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="aiforge-replay",
        description="Replay an AIForge render_spec JSON in Illustrator with a transparent multi-cursor overlay.",
    )
    parser.add_argument("spec_file", type=Path, help="Path to a DesignSpec JSON file.")
    parser.add_argument("--grid", type=_parse_grid, default=(2, 2), help="Spatial grid COLSxROWS (default: 2x2).")
    parser.add_argument("--cursors", type=int, default=None, help="Number of virtual cursors (default: cols*rows).")
    parser.add_argument("--delay", type=int, default=350, help="Delay between waves in ms (default: 350).")
    parser.add_argument(
        "--region",
        type=_parse_region,
        default=None,
        help="Overlay cursor region x,y,w,h (auto-fitted to Illustrator artboard if omitted).",
    )
    parser.add_argument(
        "--record-region",
        type=_parse_region,
        default=None,
        help="FFmpeg screen capture region x,y,w,h (auto-detects full Illustrator window if omitted).",
    )
    parser.add_argument("--no-overlay", action="store_true", help="Disable the transparent cursor overlay.")
    parser.add_argument("--record", type=Path, default=None, help="Optional MP4 path to record via ffmpeg.")
    parser.add_argument("--overwrite", action="store_true", help="Allow overwriting an existing --record file.")
    return parser


def main(argv: list[str] | None = None) -> int:
    t0 = time.perf_counter()
    logger.remove()
    logger.add(sys.stderr, level="INFO")
    logger.add(
        _PROJECT_DIR / "aiforge_replay_debug.log",
        level="DEBUG",
        format="{time:YYYY-MM-DD HH:mm:ss.SSS} | <level>{level: <8}</level> | {name}:{function}:{line} - {message}",
        rotation="5 MB",
    )
    logger.info("replay cli main_start")

    args = build_parser().parse_args(argv)
    if not args.spec_file.is_file():
        logger.error(f"Spec file not found: {args.spec_file}")
        return 1

    raw = json.loads(args.spec_file.read_text(encoding="utf-8"))
    spec = DesignSpec.model_validate(raw)
    logger.info(f"spec_loaded layers={len(spec.layers)}")

    if not args.no_overlay or args.record is not None:
        get_bridge().focus_window()
        time.sleep(0.25)
        logger.info("after_focus")

    ab = spec.document.artboards[0]
    ab_aspect = ab.width / max(ab.height, 1.0)
    overlay_region = args.region if args.region is not None else detect_illustrator_canvas_region(artboard_aspect=ab_aspect)
    record_region = args.record_region if args.record_region is not None else detect_illustrator_window_region()
    logger.info(f"overlay_region={overlay_region} record_region={record_region}")

    runner = ReplayRunner(
        spec,
        grid=args.grid,
        num_cursors=args.cursors,
        wave_delay_ms=args.delay,
        region=overlay_region,
        record_region=record_region,
        enable_overlay=not args.no_overlay,
        record_path=args.record,
        overwrite_recording=args.overwrite,
    )
    result = runner.run()
    result["region"] = list(overlay_region)
    result["overlay_region"] = list(overlay_region)
    result["record_region"] = list(record_region)
    result["record_path"] = str(args.record) if args.record else None
    result["elapsed_sec"] = round(time.perf_counter() - t0, 2)
    logger.info(f"replay_finished elapsed_sec={result['elapsed_sec']} success={result.get('success')}")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("success") else 1


if __name__ == "__main__":
    sys.exit(main())
