"""
Minimal self-contained example demonstrating qt-docshot scenes:
- Theme switching (`@theme_applier`)
- Multi-snap within a single mounted window
- Interactive QTest clicks & `wait_until`
- Sub-widget surgical cropping via `ctx.find(...)`
- Optional `live=True` scene tag

Run from the repository root:
    qt-docshot --scenes examples/demo_scenes.py capture --offscreen --gallery --output-dir .demo_out
"""
from __future__ import annotations

from qt_docshot import SceneContext, qt_compat, scene, theme_applier


@theme_applier
def apply_demo_theme(app, theme: str) -> None:
    if theme == "dark":
        app.setStyleSheet(
            "QWidget { background: #161925; color: #e5e9f0; font-size: 13px; }"
            "QPushButton { background: #3b82f6; color: white; border-radius: 6px; padding: 6px 14px; }"
            "QTabWidget::pane { border: 1px solid #2e3440; border-radius: 6px; }"
        )
    else:
        app.setStyleSheet(
            "QWidget { background: #f8fafc; color: #0f172a; font-size: 13px; }"
            "QPushButton { background: #2563eb; color: white; border-radius: 6px; padding: 6px 14px; }"
            "QTabWidget::pane { border: 1px solid #cbd5e1; border-radius: 6px; }"
        )


@scene("settings_demo", size=(640, 400), themes=["dark", "light"], wait_ms=40)
def capture_settings_demo(ctx: SceneContext):
    QtWidgets = qt_compat.QtWidgets

    win = QtWidgets.QWidget()
    win.setWindowTitle("Demo Preferences")
    root = QtWidgets.QVBoxLayout(win)

    tabs = QtWidgets.QTabWidget()

    # Tab 1: General with interactive button
    tab_general = QtWidgets.QWidget()
    g_lay = QtWidgets.QVBoxLayout(tab_general)
    status = QtWidgets.QLabel("Status: Idle")
    status.setObjectName("status_banner")
    btn = QtWidgets.QPushButton("Run Health Check")
    btn.clicked.connect(lambda: status.setText("Status: All systems nominal"))
    g_lay.addWidget(status)
    g_lay.addWidget(btn)
    g_lay.addStretch(1)

    # Tab 2: Appearance
    tab_appearance = QtWidgets.QWidget()
    a_lay = QtWidgets.QVBoxLayout(tab_appearance)
    a_lay.addWidget(QtWidgets.QLabel(f"Active theme: {ctx.theme}"))
    a_lay.addStretch(1)

    tabs.addTab(tab_general, "General")
    tabs.addTab(tab_appearance, "Appearance")
    root.addWidget(tabs)

    ctx.mount(win)
    ctx.snap("general_idle")

    # Trigger real Qt click interaction and capture updated state + cropped sub-widget
    ctx.click(btn)
    ctx.wait_until(lambda: "nominal" in status.text(), timeout_ms=1000)
    ctx.snap("general_ok")
    ctx.snap("status_crop", target=ctx.find("status_banner"))

    # Switch tab and capture without recreating the window
    tabs.setCurrentIndex(1)
    ctx.snap("appearance")

    yield win
