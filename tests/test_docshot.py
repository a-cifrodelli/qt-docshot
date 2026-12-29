"""Unit and offscreen integration tests for qt-docshot."""
from __future__ import annotations

import json
import os
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from qt_docshot import (
    CaptureRunner,
    DocshotConfig,
    SceneContext,
    SceneRegistry,
    load_config,
    qt_compat,
    scene,
    theme_applier,
)
from qt_docshot.cli import main as cli_main


def test_load_config_from_pyproject(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        """
[tool.qt_docshot]
scenes = ["docs/scenes.py"]
output_dir = "docs/img"
default_size = [1280, 720]
default_themes = ["dark", "light"]
filename_template = "{theme}/{id}.png"
mode = "offscreen"
wait_ms = 50
""",
        encoding="utf-8",
    )
    cfg = load_config(tmp_path)
    assert cfg.scenes == ["docs/scenes.py"]
    assert cfg.default_size == (1280, 720)
    assert cfg.default_themes == ["dark", "light"]
    assert cfg.mode == "offscreen"
    assert cfg.wait_ms == 50
    assert cfg.resolved_output_dir() == (tmp_path / "docs/img").resolve()


def test_capture_multisnap_subwidget_qtest_idempotency_and_teardown(tmp_path: Path) -> None:
    reg = SceneRegistry()
    applied_themes: list[str] = []
    teardown_called: list[bool] = []

    @theme_applier(registry=reg)
    def _apply_theme(app, theme: str) -> None:
        applied_themes.append(theme)
        bg = "#1e1e2e" if theme == "dark" else "#f8fafc"
        fg = "#e2e8f0" if theme == "dark" else "#0f172a"
        app.setStyleSheet(f"QWidget {{ background: {bg}; color: {fg}; }}")

    @scene("settings_dialog", size=(480, 320), themes=["dark", "light"], wait_ms=10, registry=reg)
    def _settings_scene(ctx: SceneContext):
        w = qt_compat.QtWidgets.QWidget()
        layout = qt_compat.QtWidgets.QVBoxLayout(w)
        tabs = qt_compat.QtWidgets.QTabWidget()

        tab1 = qt_compat.QtWidgets.QWidget()
        t1_lay = qt_compat.QtWidgets.QVBoxLayout(tab1)
        counter_lbl = qt_compat.QtWidgets.QLabel("Count: 0")
        counter_lbl.setObjectName("counter_badge")
        btn = qt_compat.QtWidgets.QPushButton("Increment")
        state = {"count": 0}

        def _inc() -> None:
            state["count"] += 1
            counter_lbl.setText(f"Count: {state['count']}")

        btn.clicked.connect(_inc)
        t1_lay.addWidget(counter_lbl)
        t1_lay.addWidget(btn)

        tab2 = qt_compat.QtWidgets.QLabel("Advanced Panel")
        tabs.addTab(tab1, "General")
        tabs.addTab(tab2, "Advanced")
        layout.addWidget(tabs)

        ctx.mount(w)
        ctx.snap("general")

        # Interactive QTest click + wait_until + sub-widget crop
        ctx.click(btn)
        ctx.wait_until(lambda: counter_lbl.text() == "Count: 1", timeout_ms=1000)
        ctx.snap("badge_only", target=ctx.find("counter_badge"))

        tabs.setCurrentIndex(1)
        ctx.snap("advanced")

        yield w
        teardown_called.append(True)

    @scene("live_only_scene", live=True, registry=reg)
    def _live_scene(ctx: SceneContext):
        lbl = qt_compat.QtWidgets.QLabel("Live")
        ctx.mount(lbl)
        ctx.snap()

    cfg = DocshotConfig(
        project_root=tmp_path,
        output_dir=Path("shots"),
        default_themes=["dark"],
        mode="offscreen",
        wait_ms=10,
    )
    runner = CaptureRunner(cfg, registry=reg)

    # 1st run: writes 3 snaps x 2 themes = 6 PNGs (live scene excluded)
    s1 = runner.run(generate_gallery=True)
    assert s1.ok is True
    assert len(s1.records) == 6
    assert all(r.status == "written" for r in s1.records)
    assert applied_themes == ["dark", "light"]
    assert len(teardown_called) == 2

    # Check sub-widget snap is strictly smaller than full dialog
    full_rec = next(r for r in s1.records if r.snap_name == "general" and r.theme == "dark")
    badge_rec = next(r for r in s1.records if r.snap_name == "badge_only" and r.theme == "dark")
    assert badge_rec.width <= full_rec.width
    assert badge_rec.height < full_rec.height

    # Manifest and gallery written
    manifest = json.loads((tmp_path / "shots" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["total_snaps"] == 6
    assert manifest["written"] == 6
    assert (tmp_path / "shots" / "GALLERY.md").is_file()

    # 2nd run: idempotent -> all unchanged
    s2 = runner.run()
    assert s2.ok is True
    assert all(r.status == "unchanged" for r in s2.records)

    # Strict check passes when files match
    s_chk = runner.run(check_only=True, strict_check=True)
    assert s_chk.ok is True

    # Corrupt one PNG -> strict check detects stale file
    Path(full_rec.output_path).write_bytes(b"stale")
    s_stale = runner.run(check_only=True, strict_check=True)
    assert s_stale.ok is False
    assert any(r.status == "stale" for r in s_stale.records)

    # Live scene runs only when include_live or only_live is set
    s_live = runner.run(only_live=True)
    assert s_live.ok is True
    assert len(s_live.records) == 1
    assert s_live.records[0].scene_id == "live_only_scene"


def test_cli_list_capture_and_check(tmp_path: Path, capsys) -> None:
    scene_file = tmp_path / "my_scenes.py"
    scene_file.write_text(
        """
from qt_docshot import SceneContext, qt_compat, scene

@scene("hello_box", size=(320, 180), wait_ms=5)
def _hello(ctx: SceneContext):
    lbl = qt_compat.QtWidgets.QLabel("Hello qt-docshot")
    ctx.mount(lbl)
    ctx.snap()
""",
        encoding="utf-8",
    )

    rc_list = cli_main(["--root", str(tmp_path), "--scenes", "my_scenes.py", "list"])
    assert rc_list == 0
    assert "hello_box" in capsys.readouterr().out

    out_dir = tmp_path / "out_shots"
    rc_cap = cli_main(
        [
            "--root",
            str(tmp_path),
            "--scenes",
            "my_scenes.py",
            "capture",
            "--offscreen",
            "--output-dir",
            str(out_dir),
        ]
    )
    assert rc_cap == 0
    assert (out_dir / "default" / "hello_box.png").is_file()

    rc_chk = cli_main(
        [
            "--root",
            str(tmp_path),
            "--scenes",
            "my_scenes.py",
            "check",
            "--strict",
            "--offscreen",
            "--output-dir",
            str(out_dir),
        ]
    )
    assert rc_chk == 0
