"""Command-line interface for `qt-docshot`."""
from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from qt_docshot.config import load_config
from qt_docshot.registry import DEFAULT_REGISTRY, load_scene_sources
from qt_docshot.runner import CaptureRunner


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="qt-docshot",
        description="Deterministic, idempotent documentation screenshot generator for Qt (PySide6/PyQt6).",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path.cwd(),
        help="Project root containing pyproject.toml (default: current directory).",
    )
    parser.add_argument(
        "--scenes",
        action="append",
        default=None,
        help="Scene module or .py file to load (overrides pyproject.toml; repeatable).",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    # list
    p_list = sub.add_parser("list", help="List registered scenes without rendering.")
    p_list.add_argument("--include-live", action="store_true", help="Include live=True scenes.")

    # capture
    p_cap = sub.add_parser("capture", help="Capture screenshots for registered scenes.")
    _add_run_flags(p_cap)
    p_cap.add_argument("--gallery", action="store_true", help="Also generate GALLERY.md.")

    # check
    p_chk = sub.add_parser("check", help="Verify scenes render cleanly without writing PNGs.")
    _add_run_flags(p_chk)
    p_chk.add_argument(
        "--strict",
        action="store_true",
        help="Fail if any rendered PNG differs from the file currently on disk.",
    )
    return parser


def _add_run_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--scene", action="append", dest="scene_filter", help="Run only specific scene id(s).")
    parser.add_argument("--theme", action="append", dest="theme_filter", help="Run only specific theme(s).")
    parser.add_argument("--output-dir", type=Path, default=None, help="Override output directory.")
    mode_grp = parser.add_mutually_exclusive_group()
    mode_grp.add_argument("--offscreen", action="store_true", help="Use QT_QPA_PLATFORM=offscreen.")
    mode_grp.add_argument("--native", action="store_true", help="Use native OS Qt rendering.")
    parser.add_argument("--include-live", action="store_true", help="Include scenes marked live=True.")
    parser.add_argument("--only-live", action="store_true", help="Run ONLY scenes marked live=True.")


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    root = args.root.resolve()
    cfg = load_config(root)
    if args.scenes:
        cfg.scenes = list(args.scenes)

    if not cfg.scenes:
        print(
            "qt-docshot: no scene sources configured. Set `scenes` in [tool.qt_docshot] "
            "or pass `--scenes path/to/scenes.py`.",
            file=sys.stderr,
        )
        return 2

    DEFAULT_REGISTRY.clear()
    load_scene_sources(cfg.scenes, project_root=root)

    if args.command == "list":
        specs = DEFAULT_REGISTRY.list_scenes(include_live=bool(args.include_live))
        if not specs:
            print("No scenes registered.")
            return 0
        for sp in specs:
            themes = ", ".join(sp.themes or cfg.default_themes)
            size = sp.size or cfg.default_size
            live_tag = " [live]" if sp.live else ""
            print(f"- {sp.scene_id}{live_tag} ({size[0]}x{size[1]} | themes: {themes})")
        return 0

    if getattr(args, "output_dir", None) is not None:
        cfg.output_dir = args.output_dir

    mode_override: str | None = None
    if getattr(args, "offscreen", False):
        mode_override = "offscreen"
    elif getattr(args, "native", False):
        mode_override = "native"

    runner = CaptureRunner(cfg, registry=DEFAULT_REGISTRY)
    is_check = args.command == "check"
    summary = runner.run(
        scene_filter=args.scene_filter,
        theme_filter=args.theme_filter,
        mode_override=mode_override,
        include_live=bool(args.include_live),
        only_live=bool(args.only_live),
        check_only=is_check,
        strict_check=bool(getattr(args, "strict", False)),
        generate_gallery=bool(getattr(args, "gallery", False)),
    )

    for rec in summary.records:
        label = f"{rec.scene_id}_{rec.snap_name}" if rec.snap_name else rec.scene_id
        print(
            f"[{rec.status.upper():9s}] {rec.theme}/{label} "
            f"({rec.width}x{rec.height}, {rec.duration_ms:.0f}ms) -> {rec.output_path}"
        )

    for err in summary.errors:
        print(
            f"[ERROR    ] {err['theme']}/{err['scene_id']}: {err['error']}",
            file=sys.stderr,
        )

    if not summary.ok:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
