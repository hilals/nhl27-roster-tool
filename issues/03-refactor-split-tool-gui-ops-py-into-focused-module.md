---
id: 03
title: Refactor: split tool/gui/ops.py into focused modules
milestone: M0 Foundations
labels: area:backend, type:refactor
depends: 01
---

## Why
`ops.py` mixes player editing, portraits, transfers, lines, DFO sync and package export. It is the main merge-conflict and confusion hotspot for AI agents.

## Scope
Split into a package `tool/gui/ops/` with `players.py`, `portraits.py`, `transfers.py`, `lines.py`, `sync_ops.py`, `package.py`, plus `__init__.py` re-exporting every public name so `server.py` keeps working unchanged.

## Acceptance criteria
- Pure move/rename: **no behaviour change**. The tests from {#01} pass before and after.
- No module over ~500 lines. `server.py` imports are unchanged or trivially updated.
- Manual smoke test checklist in the PR: open GUI, edit a player, change lines, run DFO preview, export package.

## Notes
Do this in several small commits (one module per commit). Do not rename public functions.
