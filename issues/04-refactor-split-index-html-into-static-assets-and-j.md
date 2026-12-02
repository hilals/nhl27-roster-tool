---
id: 04
title: Refactor: split index.html into static assets and JS modules
milestone: M0 Foundations
labels: area:frontend, type:refactor
depends: 01
---

## Why
`tool/gui/index.html` is a single ~80 KB file. Adding league selectors, X-Factor tooltips and diff views to it will become unmanageable.

## Scope
- Serve `tool/gui/static/{app.css, js/*.js}` from `server.py` (plain ES modules, **no build step, no npm, no framework**).
- Split by tab: `players.js`, `teams.js`, `lines.js`, `portraits.js`, `tools.js`, `api.js`, `ui.js`.
- Keep a single-command start (`run_gui.bat`).

## Acceptance criteria
- UI looks and behaves identically (screenshot comparison of each tab in the PR).
- The setup overlay/game-folder picker still works on first run.
- Page loads from the packaged zip layout too (relative paths only).

## Out of scope
Rewriting in React/Flutter (decision: stay with plain web UI; see ROADMAP).
