# Contributing to SubmitFit

Thanks for helping! Bug reports, presets with well-sourced limits, translations and code are all welcome.

## Ground rules

- **Privacy is a feature.** Never add network calls, telemetry, analytics, update pings, accounts or cloud services.
  SubmitFit must work with the network cable unplugged.
- **Never touch originals.** Any code path that writes files must go through the engine's exclusive-create export.
- Keep the engine (`submitfit/core`) free of Qt imports so it stays testable headless.
- New dependencies need a license compatible with MIT distribution. Add them to `requirements.txt`,
  `THIRD_PARTY_NOTICES.md`, and the allow-list in `scripts/check_licenses.py`.

## Development setup

```bash
git clone https://github.com/12coolmuy/SubmitFit.git
cd SubmitFit
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
python -m submitfit            # run the app
python -m pytest               # run the tests (FFmpeg on PATH enables the video/audio tests)
```

Handy scripts:

| Script | Purpose |
|---|---|
| `scripts/sample_files.py DIR` | Generate a synthetic demo collection for manual testing |
| `scripts/take_screenshots.py` | Re-capture the README/website screenshots from the real app |
| `scripts/make_assets.py` | Render the icon (PNG/ICO) and promotional banner |
| `scripts/check_licenses.py` | Validate dependency licenses |
| `pyinstaller SubmitFit.spec` | Build `dist/SubmitFit.exe` |

## Project layout

```
submitfit/core/    compression engine: budget.py, image.py, media.py, pdf.py, office.py, engine.py
submitfit/ui/      PySide6 interface: main_window.py, widgets.py, theme.py, icons.py, worker.py
tests/             pytest suite (engine, compressors, budget maths, headless UI)
docs/              GitHub Pages website
```

## Pull requests

1. Open an issue first for larger changes, so we can agree on the approach.
2. Add or update tests. `python -m pytest` must pass.
3. Keep the UI consistent: use the theme tokens in `theme.py`, not hard-coded colours.
4. Add an entry under "Unreleased" in `CHANGELOG.md`.

## Releasing (maintainers)

1. Bump `__version__` in `submitfit/__init__.py` and move the changelog entries under the new version.
2. Tag `vX.Y.Z` and push the tag. The Release workflow tests, builds, self-tests both executables
   and publishes the GitHub release.
