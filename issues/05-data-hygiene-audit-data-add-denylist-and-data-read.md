---
id: 05
title: Data hygiene: audit data/, add denylist and data README
milestone: M0 Foundations
labels: area:data, type:chore, legal
depends: 
---

## Why
The repo is public (or may become so) and the tool must never redistribute EA game data, player ratings copied from EA, or scraped third-party datasets we have no right to republish.

## Scope
- Audit `data/` (`ahl_rosters.txt`, `api32.txt`, `ea300.txt`, `nhlratings.txt`, ...). For each file record: source, how it is produced, whether it may be published. Write `data/README.md`.
- Anything that is EA-derived or from a third party with restrictive terms: move to `.gitignore`, keep generator scripts instead of outputs, and make the tool create it on first run or degrade gracefully when missing.
- Add `scripts/check_data_hygiene.py` that fails if a denylisted path/pattern is tracked (used by CI, {#02}).
- Add `DATA_POLICY.md` (short): what may be committed, what may be shared via the export package.

## Acceptance criteria
- Fresh clone + `run_gui.bat` still starts and shows a helpful message for missing optional data.
- `git ls-files` contains no denylisted file; `git log` history review noted in the PR (rewriting history is **out of scope**: ask the maintainer).
- Check script has tests.

## Notes
Descriptions we write ourselves (e.g. X-Factor text in {#14}) are fine to publish; copied EA text is not.
