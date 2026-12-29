"""Declarative scene and theme-applier registry."""
from __future__ import annotations

import importlib
import importlib.util
import sys
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class SceneSpec:
    """Metadata and callable for a registered documentation screenshot scene."""

    scene_id: str
    fn: Callable[..., Any]
    size: tuple[int, int] | None = None
    themes: list[str] | None = None
    wait_ms: int | None = None
    live: bool = False
    caption: str = ""
    tags: list[str] = field(default_factory=list)


class SceneRegistry:
    """Holds registered scenes and the optional theme-applier callback."""

    def __init__(self) -> None:
        self._scenes: dict[str, SceneSpec] = {}
        self._theme_applier: Callable[[Any, str], None] | None = None

    def register_scene(self, spec: SceneSpec) -> SceneSpec:
        self._scenes[spec.scene_id] = spec
        return spec

    def set_theme_applier(self, fn: Callable[[Any, str], None]) -> Callable[[Any, str], None]:
        self._theme_applier = fn
        return fn

    @property
    def theme_applier(self) -> Callable[[Any, str], None] | None:
        return self._theme_applier

    def list_scenes(
        self,
        *,
        scene_filter: Sequence[str] | None = None,
        include_live: bool = False,
        only_live: bool = False,
    ) -> list[SceneSpec]:
        wanted = set(scene_filter) if scene_filter else None
        out: list[SceneSpec] = []
        for spec in self._scenes.values():
            if wanted is not None and spec.scene_id not in wanted:
                continue
            if only_live and not spec.live:
                continue
            if not include_live and not only_live and spec.live:
                continue
            out.append(spec)
        return out

    def clear(self) -> None:
        self._scenes.clear()
        self._theme_applier = None


DEFAULT_REGISTRY = SceneRegistry()


def scene(
    scene_id: str,
    *,
    size: tuple[int, int] | None = None,
    themes: Iterable[str] | None = None,
    wait_ms: int | None = None,
    live: bool = False,
    caption: str = "",
    tags: Iterable[str] | None = None,
    registry: SceneRegistry | None = None,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Decorator registering an external scene function for screenshot capture."""

    def _decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
        target_reg = registry or DEFAULT_REGISTRY
        spec = SceneSpec(
            scene_id=scene_id,
            fn=fn,
            size=size,
            themes=list(themes) if themes is not None else None,
            wait_ms=wait_ms,
            live=bool(live),
            caption=caption,
            tags=list(tags) if tags is not None else [],
        )
        target_reg.register_scene(spec)
        return fn

    return _decorator


def theme_applier(
    fn: Callable[[Any, str], None] | None = None,
    *,
    registry: SceneRegistry | None = None,
) -> Any:
    """Decorator registering the host project's theme switcher `(app, theme) -> None`."""

    def _register(func: Callable[[Any, str], None]) -> Callable[[Any, str], None]:
        target_reg = registry or DEFAULT_REGISTRY
        target_reg.set_theme_applier(func)
        return func

    if fn is not None:
        return _register(fn)
    return _register


def load_scene_sources(sources: Sequence[str], project_root: Path) -> None:
    """Imports scene modules (dotted names) or standalone `.py` files."""
    root_str = str(project_root.resolve())
    if root_str not in sys.path:
        sys.path.insert(0, root_str)

    for src in sources:
        clean = str(src).strip()
        if not clean:
            continue
        candidate_path = Path(clean)
        if not candidate_path.is_absolute():
            candidate_path = (project_root / candidate_path).resolve()

        if clean.endswith(".py") or candidate_path.is_file():
            if not candidate_path.is_file():
                raise FileNotFoundError(f"Scene file not found: {clean}")
            mod_name = f"_qt_docshot_scene_{candidate_path.stem}_{abs(hash(str(candidate_path)))}"
            spec = importlib.util.spec_from_file_location(mod_name, str(candidate_path))
            if spec is None or spec.loader is None:
                raise ImportError(f"Unable to load scene file: {candidate_path}")
            module = importlib.util.module_from_spec(spec)
            sys.modules[mod_name] = module
            spec.loader.exec_module(module)
        else:
            importlib.import_module(clean)
