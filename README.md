# qt-docshot

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Qt: PySide6 / PyQt6](https://img.shields.io/badge/Qt-PySide6%20%7C%20PyQt6-41CD52?logo=qt&logoColor=white)](https://www.qt.io/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Code style: Ruff](https://img.shields.io/badge/code%20style-ruff-261230?logo=ruff)](https://docs.astral.sh/ruff/)

**Deterministic, idempotent documentation screenshot generator for PySide6 and PyQt6 applications.**

Keep your documentation screenshots automatically up to date as your UI evolves — without taking manual screenshots, without adding any code or decorators inside your application's `src/` package, and without noisy Git diffs when nothing visually changed.

---

## Why `qt-docshot`?

- **Zero invasion in `src/`**: scenes live in external files (just like `tests/`). Your production app never imports `qt_docshot`.
- **Uniform API across all complexity levels**: fixture-driven states, `QTest` UI interactions (`click`, `type_text`, `wait_until`), and opt-in `live=True` backend scenes all use the exact same `@scene` + `SceneContext` interface.
- **Multi-snap & sub-widget cropping**: mount a window once, switch tabs or trigger actions, and capture multiple PNGs (`ctx.snap("tab_a")`, `ctx.snap("tab_b")`) or crop a single child widget (`target=ctx.find("status_bar")`).
- **Idempotent Git-friendly output**: PNG files are overwritten **only** when their SHA-256 changes.
- **CI-ready**: run headless with `--offscreen` and validate screenshot freshness with `qt-docshot check --strict`.
- **Binding-agnostic**: automatically uses whichever Qt6 binding (`PySide6` or `PyQt6`) is already installed in your project.

---

## Installation

Add `qt-docshot` to your project's optional `docs` or `dev` dependencies in `pyproject.toml`:

```toml
[project.optional-dependencies]
docs = [
    "qt-docshot @ git+https://github.com/a-cifrodelli/qt-docshot.git",
]
```

Or install directly with `pip`:

```bash
pip install "qt-docshot @ git+https://github.com/a-cifrodelli/qt-docshot.git"
```

---

## Quickstart

### 1. Configure `[tool.qt_docshot]` in `pyproject.toml`

```toml
[tool.qt_docshot]
scenes = ["docs/doc_scenes.py"]
output_dir = "docs/assets/screenshots"
default_size = [1280, 800]
default_themes = ["dark", "light"]
filename_template = "{theme}/{id}.png"
mode = "native"   # "native" for crisp docs, "offscreen" for headless CI
wait_ms = 120
```

### 2. Write external scenes (`docs/doc_scenes.py`)

```python
from qt_docshot import SceneContext, scene, theme_applier
from my_app.ui import SettingsDialog, apply_app_theme


@theme_applier
def apply_theme(app, theme: str) -> None:
    apply_app_theme(app, theme)


@scene("settings", size=(960, 640), themes=["dark", "light"])
def capture_settings(ctx: SceneContext):
    dlg = SettingsDialog()
    ctx.mount(dlg)

    # 1. Capture initial tab -> dark/settings_general.png
    ctx.snap("general")

    # 2. Interact via QTest and capture a specific child widget
    ctx.click(ctx.find("test_connection_btn"))
    ctx.wait_until(lambda: dlg.status_label.text() == "Connected", timeout_ms=2000)
    ctx.snap("status_badge", target=dlg.status_label)

    # 3. Switch tab without recreating the dialog -> dark/settings_appearance.png
    dlg.tabs.setCurrentIndex(1)
    ctx.snap("appearance")

    # Optional teardown (generator style, just like pytest fixtures)
    yield dlg
    dlg.close()
```

### 3. Capture & verify via CLI

```bash
# List all registered scenes
qt-docshot list

# Capture all deterministic scenes (writes only changed PNGs + manifest.json)
qt-docshot capture

# Regenerate a single scene and theme, plus an index GALLERY.md
qt-docshot capture --scene settings --theme dark --gallery

# Run headless in CI and fail if any PNG on disk is stale
qt-docshot check --offscreen --strict

# Include scenes tagged with live=True (requiring an external server/backend)
qt-docshot capture --include-live
```

---

## Use Cases

| Use Case | How `qt-docshot` handles it |
|---|---|
| **Always-fresh README / User Guide images** | Stable paths (`docs/assets/screenshots/dark/settings_general.png`) updated with one command and SHA-256 idempotency. |
| **Multi-theme verification** | Register `@theme_applier` once; every scene is automatically rendered across all configured themes. |
| **Deep / hard-to-reach UI states** | Inject recorded fixtures or drive real widgets with `ctx.click()`, `ctx.type_text()`, `ctx.press_key()`, and `ctx.wait_until()`. |
| **Surgical component crops** | Pass `target=widget` or `target=ctx.find("object_name")` to grab only a toolbar, card, or badge — no hardcoded coordinates. |
| **Live backend / end-to-end shots** | Tag the scene with `@scene("live_dashboard", live=True)` so normal/CI runs skip it while `--include-live` or `--only-live` captures it. |
| **CI visual drift gate** | Run `qt-docshot check --offscreen --strict` in GitHub Actions to catch broken scenes or outdated doc screenshots. |

---

## Repository Structure

```text
qt-docshot/
├── pyproject.toml                # Package metadata, CLI entrypoint, Ruff & Pytest config
├── LICENSE                       # MIT License
├── README.md
├── examples/
│   └── demo_scenes.py            # Self-contained multi-snap + QTest example
├── src/
│   └── qt_docshot/
│       ├── __init__.py           # Public API exports
│       ├── qt_compat.py          # Lazy PySide6 / PyQt6 binding auto-detection
│       ├── config.py             # [tool.qt_docshot] loader from pyproject.toml
│       ├── registry.py           # @scene, @theme_applier, dynamic module/file loader
│       ├── context.py            # SceneContext (mount, snap, find, QTest, wait_until)
│       ├── runner.py             # CaptureRunner, idempotent PNG writer, manifest & gallery
│       └── cli.py                # `qt-docshot` CLI (list, capture, check)
└── tests/
    └── test_docshot.py           # Offscreen unit & CLI integration test suite
```

---

## Development

```bash
pip install -e ".[pyside6,dev]"
ruff check src tests examples
pytest
```

Try the bundled demo:

```bash
qt-docshot --scenes examples/demo_scenes.py capture --offscreen --gallery --output-dir .demo_out
```

---

## License

Released under the [MIT License](LICENSE).
