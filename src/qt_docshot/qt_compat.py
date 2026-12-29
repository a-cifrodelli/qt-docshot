"""Qt binding auto-detection for PySide6 and PyQt6."""
from __future__ import annotations

import os
from typing import Any

BINDING_NAME: str = ""
QtCore: Any = None
QtGui: Any = None
QtWidgets: Any = None
QtTest: Any = None


def _load_binding(name: str) -> bool:
    global BINDING_NAME, QtCore, QtGui, QtWidgets, QtTest
    if name == "PySide6":
        try:
            from PySide6 import QtCore as _c
            from PySide6 import QtGui as _g
            from PySide6 import QtTest as _t
            from PySide6 import QtWidgets as _w

            BINDING_NAME = "PySide6"
            QtCore, QtGui, QtWidgets, QtTest = _c, _g, _w, _t
            return True
        except ImportError:
            return False
    if name == "PyQt6":
        try:
            from PyQt6 import QtCore as _c
            from PyQt6 import QtGui as _g
            from PyQt6 import QtTest as _t
            from PyQt6 import QtWidgets as _w

            BINDING_NAME = "PyQt6"
            QtCore, QtGui, QtWidgets, QtTest = _c, _g, _w, _t
            return True
        except ImportError:
            return False
    return False


def ensure_qt_loaded() -> str:
    """Loads PySide6 or PyQt6 lazily and returns the active binding name."""
    if BINDING_NAME:
        return BINDING_NAME

    preferred = os.environ.get("QT_DOCSHOT_BINDING", "").strip()
    candidates = [preferred] if preferred in ("PySide6", "PyQt6") else ["PySide6", "PyQt6"]
    for candidate in candidates:
        if _load_binding(candidate):
            return BINDING_NAME

    raise RuntimeError(
        "No supported Qt binding found. Install either PySide6 or PyQt6 in your environment "
        "(e.g. `pip install PySide6` or `pip install PyQt6`)."
    )
