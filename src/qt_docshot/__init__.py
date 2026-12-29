"""qt-docshot: Deterministic, idempotent documentation screenshot generator for Qt apps."""
from __future__ import annotations

from qt_docshot.config import DocshotConfig, load_config
from qt_docshot.context import SceneContext, SnapRecord
from qt_docshot.registry import DEFAULT_REGISTRY, SceneRegistry, SceneSpec, scene, theme_applier
from qt_docshot.runner import CaptureRunner, RunSummary

__all__ = [
    "CaptureRunner",
    "DEFAULT_REGISTRY",
    "DocshotConfig",
    "RunSummary",
    "SceneContext",
    "SceneRegistry",
    "SceneSpec",
    "SnapRecord",
    "load_config",
    "scene",
    "theme_applier",
]

__version__ = "0.1.0"
