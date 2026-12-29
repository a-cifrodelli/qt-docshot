"""Scene execution context providing mount, multi-snap, QTest interactions, and wait helpers."""
from __future__ import annotations

import hashlib
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from qt_docshot import qt_compat


@dataclass
class SnapRecord:
    """Metadata for a single captured PNG screenshot."""

    scene_id: str
    snap_name: str | None
    theme: str
    output_path: str
    width: int
    height: int
    sha256: str
    status: str  # "written" | "unchanged" | "stale" | "checked"
    duration_ms: float


def _grab_widget_png_bytes(widget: Any) -> tuple[bytes, int, int]:
    """Captures `widget` via `widget.grab()` and encodes to deterministic PNG bytes."""
    pixmap = widget.grab()
    if pixmap.isNull():
        raise RuntimeError(f"Failed to grab pixmap for widget {widget!r} (null pixmap).")

    qbytes = qt_compat.QtCore.QByteArray()
    qbuf = qt_compat.QtCore.QBuffer(qbytes)
    open_mode = (
        qt_compat.QtCore.QIODevice.OpenModeFlag.WriteOnly
        if hasattr(qt_compat.QtCore.QIODevice, "OpenModeFlag")
        else qt_compat.QtCore.QIODevice.WriteOnly
    )
    qbuf.open(open_mode)
    ok = pixmap.save(qbuf, "PNG")
    qbuf.close()
    if not ok:
        raise RuntimeError(f"Failed to encode PNG bytes for widget {widget!r}.")

    return bytes(qbytes.data()), int(pixmap.width()), int(pixmap.height())


class SceneContext:
    """
    Uniform helper passed to every scene function (fixture-based, interactive, or live).
    Supports mounting widgets, capturing one or more snaps, sub-widget targeting,
    QTest UI interactions, and predicate-based waiting.
    """

    def __init__(
        self,
        *,
        app: Any,
        scene_id: str,
        theme: str,
        size: tuple[int, int],
        default_wait_ms: int,
        tmp_dir: Path,
        path_resolver: Callable[[str | None], Path],
        check_only: bool = False,
        strict_check: bool = False,
    ) -> None:
        self.app = app
        self.scene_id = scene_id
        self.theme = theme
        self.size = size
        self.default_wait_ms = default_wait_ms
        self.tmp_dir = tmp_dir
        self._path_resolver = path_resolver
        self._check_only = check_only
        self._strict_check = strict_check
        self._mounted: list[Any] = []
        self._primary_widget: Any | None = None
        self.records: list[SnapRecord] = []

    def mount(self, widget: Any, *, size: tuple[int, int] | None = None) -> Any:
        """Resizes, shows off-viewport (preserving real native resize/layout events), and flushes Qt events."""
        w, h = size or self.size
        wa_enum = getattr(qt_compat.QtCore.Qt, "WidgetAttribute", qt_compat.QtCore.Qt)
        if hasattr(wa_enum, "WA_ShowWithoutActivating"):
            widget.setAttribute(wa_enum.WA_ShowWithoutActivating, True)
        # Move off-screen instead of WA_DontShowOnScreen so Qt still delivers real
        # native resizeEvent / LayoutRequest events to QScrollArea and QTextBrowser children.
        widget.move(-32000, -32000)
        widget.resize(w, h)
        widget.show()
        self._primary_widget = widget
        if widget not in self._mounted:
            self._mounted.append(widget)
        self.app.sendPostedEvents(None, 0)
        self.wait(40)
        return widget

    def wait(self, ms: int) -> None:
        """Processes Qt events smoothly for `ms` milliseconds."""
        self.app.processEvents()
        if ms <= 0:
            return
        deadline = time.perf_counter() + (ms / 1000.0)
        while time.perf_counter() < deadline:
            self.app.processEvents()
            remaining = deadline - time.perf_counter()
            if remaining > 0:
                time.sleep(min(0.015, remaining))
        self.app.processEvents()

    def wait_until(
        self,
        predicate: Callable[[], bool],
        *,
        timeout_ms: int = 5000,
        poll_ms: int = 25,
    ) -> bool:
        """Spins the Qt event loop until `predicate()` returns truthy or `timeout_ms` expires."""
        deadline = time.perf_counter() + (max(1, timeout_ms) / 1000.0)
        while True:
            self.app.processEvents()
            if predicate():
                return True
            if time.perf_counter() >= deadline:
                raise TimeoutError(
                    f"Scene '{self.scene_id}': wait_until() timed out after {timeout_ms}ms."
                )
            time.sleep(min(poll_ms / 1000.0, max(0.005, deadline - time.perf_counter())))

    def find(self, object_name: str, root: Any | None = None) -> Any:
        """Finds a descendant QWidget by its Qt `objectName`."""
        base = root or self._primary_widget
        if base is None:
            raise RuntimeError("No mounted widget to search. Call `ctx.mount(widget)` first.")
        found = base.findChild(qt_compat.QtWidgets.QWidget, object_name)
        if found is None:
            raise LookupError(
                f"Widget with objectName='{object_name}' not found under {base!r}."
            )
        return found

    def click(self, widget: Any) -> None:
        """Performs a left mouse click on `widget` using QTest."""
        left_btn = (
            qt_compat.QtCore.Qt.MouseButton.LeftButton
            if hasattr(qt_compat.QtCore.Qt, "MouseButton")
            else qt_compat.QtCore.Qt.LeftButton
        )
        qt_compat.QtTest.QTest.mouseClick(widget, left_btn)
        self.app.processEvents()

    def type_text(self, widget: Any, text: str) -> None:
        """Focuses `widget` and types `text` via QTest keyClicks."""
        widget.setFocus()
        self.app.processEvents()
        qt_compat.QtTest.QTest.keyClicks(widget, text)
        self.app.processEvents()

    def press_key(self, widget: Any, key: Any) -> None:
        """Sends a Qt key press to `widget` via QTest (accepts Qt.Key or key name string)."""
        if isinstance(key, str):
            key_enum = getattr(qt_compat.QtCore.Qt, "Key", qt_compat.QtCore.Qt)
            attr_name = key if key.startswith("Key_") else f"Key_{key}"
            key_val = getattr(key_enum, attr_name)
        else:
            key_val = key
        qt_compat.QtTest.QTest.keyClick(widget, key_val)
        self.app.processEvents()

    def snap(
        self,
        name: str | None = None,
        *,
        target: Any | None = None,
        wait_ms: int | None = None,
    ) -> SnapRecord:
        """
        Captures a screenshot of `target` (or the currently mounted widget).
        Idempotently writes the PNG only when its SHA-256 differs from disk.
        """
        t0 = time.perf_counter()
        widget = target or self._primary_widget
        if widget is None:
            raise RuntimeError(
                f"Scene '{self.scene_id}': no widget to capture. "
                "Call `ctx.mount(widget)` or pass `target=widget`."
            )
        if not widget.isVisible():
            self.mount(widget)

        settle = self.default_wait_ms if wait_ms is None else max(0, int(wait_ms))
        self.app.sendPostedEvents(None, 0)
        self.app.processEvents()
        if widget.layout() is not None:
            widget.layout().activate()
        self.wait(settle)
        self.app.sendPostedEvents(None, 0)
        self.app.processEvents()

        png_bytes, width, height = _grab_widget_png_bytes(widget)
        digest = hashlib.sha256(png_bytes).hexdigest()
        out_path = self._path_resolver(name)

        existing_digest: str | None = None
        if out_path.is_file():
            existing_digest = hashlib.sha256(out_path.read_bytes()).hexdigest()

        if self._check_only:
            if self._strict_check and existing_digest != digest:
                status = "stale"
            else:
                status = "checked"
        else:
            if existing_digest == digest:
                status = "unchanged"
            else:
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_bytes(png_bytes)
                status = "written"

        record = SnapRecord(
            scene_id=self.scene_id,
            snap_name=name,
            theme=self.theme,
            output_path=str(out_path),
            width=width,
            height=height,
            sha256=digest,
            status=status,
            duration_ms=round((time.perf_counter() - t0) * 1000.0, 1),
        )
        self.records.append(record)
        return record

    def cleanup(self) -> None:
        """Closes any still-valid widgets mounted through `ctx.mount()`."""
        for widget in reversed(self._mounted):
            try:
                if qt_compat.BINDING_NAME == "PySide6":
                    import shiboken6

                    if not shiboken6.isValid(widget):
                        continue
                elif qt_compat.BINDING_NAME == "PyQt6":
                    from PyQt6 import sip

                    if sip.isdeleted(widget):
                        continue
                wa_enum = getattr(qt_compat.QtCore.Qt, "WidgetAttribute", qt_compat.QtCore.Qt)
                deletes_on_close = bool(
                    hasattr(wa_enum, "WA_DeleteOnClose")
                    and widget.testAttribute(wa_enum.WA_DeleteOnClose)
                )
                widget.close()
                if not deletes_on_close:
                    widget.deleteLater()
            except Exception:
                pass
        self._mounted.clear()
        self._primary_widget = None
        self.app.processEvents()
