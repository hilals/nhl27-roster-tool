---
id: 32
title: Packaging: one-click Windows distribution
milestone: M5 Packaging and release
labels: area:packaging, type:feature
depends: 01, 02, 05
---

## Scope
Build a zip (and optionally an embedded-Python bundle) that runs without a system Python: `run_gui.bat` + bundled interpreter or a PyInstaller exe. Include version number, update-check that only reads the GitHub releases page, and release workflow producing artifacts from tags.

## Acceptance criteria
- Tested on a clean Windows VM/user without Python.
- Package contains no EA data and passes the hygiene check ({#05}).
- README: install in under 5 steps.
