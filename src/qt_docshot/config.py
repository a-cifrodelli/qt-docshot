"""Configuration loader for `[tool.qt_docshot]` in `pyproject.toml`."""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib  # type: ignore[import-not-found]


@dataclass
class DocshotConfig:
    """Declarative configuration for a `qt-docshot` capture run."""

    project_root: Path = field(default_factory=Path.cwd)
    scenes: list[str] = field(default_factory=list)
    output_dir: Path = field(default_factory=lambda: Path("docs/assets/screenshots"))
    default_size: tuple[int, int] = (1440, 900)
    default_themes: list[str] = field(default_factory=lambda: ["default"])
    filename_template: str = "{theme}/{id}.png"
    mode: str = "native"  # "native" | "offscreen"
    wait_ms: int = 120
    manifest_name: str = "manifest.json"

    def resolved_output_dir(self) -> Path:
        if self.output_dir.is_absolute():
            return self.output_dir
        return (self.project_root / self.output_dir).resolve()


def _parse_size(raw: Any, fallback: tuple[int, int]) -> tuple[int, int]:
    if isinstance(raw, (list, tuple)) and len(raw) == 2:
        try:
            return (max(1, int(raw[0])), max(1, int(raw[1])))
        except (TypeError, ValueError):
            return fallback
    return fallback


def load_config(project_root: Path | None = None) -> DocshotConfig:
    """Loads `[tool.qt_docshot]` from `<project_root>/pyproject.toml` if present."""
    root = (project_root or Path.cwd()).resolve()
    cfg = DocshotConfig(project_root=root)
    pyproject = root / "pyproject.toml"
    if not pyproject.is_file():
        return cfg

    data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    section = data.get("tool", {}).get("qt_docshot", {})
    if not isinstance(section, dict):
        return cfg

    raw_scenes = section.get("scenes")
    if isinstance(raw_scenes, str):
        cfg.scenes = [raw_scenes]
    elif isinstance(raw_scenes, list):
        cfg.scenes = [str(s) for s in raw_scenes if str(s).strip()]

    if section.get("output_dir"):
        cfg.output_dir = Path(str(section["output_dir"]))

    cfg.default_size = _parse_size(section.get("default_size"), cfg.default_size)

    raw_themes = section.get("default_themes") or section.get("themes")
    if isinstance(raw_themes, str):
        cfg.default_themes = [raw_themes]
    elif isinstance(raw_themes, list) and raw_themes:
        cfg.default_themes = [str(t) for t in raw_themes if str(t).strip()]

    if section.get("filename_template"):
        cfg.filename_template = str(section["filename_template"])

    raw_mode = str(section.get("mode", cfg.mode)).strip().lower()
    if raw_mode in ("native", "offscreen"):
        cfg.mode = raw_mode

    if section.get("wait_ms") is not None:
        cfg.wait_ms = max(0, int(section["wait_ms"]))

    if section.get("manifest_name"):
        cfg.manifest_name = str(section["manifest_name"])

    return cfg
