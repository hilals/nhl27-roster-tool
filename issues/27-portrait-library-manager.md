---
id: 27
title: Portrait library manager
milestone: M4 Editing quality of life
labels: area:frontend, area:portraits, type:feature
depends: 04
---

## Scope
Grid of all portraits in `user/portrait_override`: preview, replace with PNG/JPG (converted to 512x340 DXT5 with 10 mips by the existing code), remove (placeholder), rename/re-link to another player id, find players missing a portrait. Bulk import from a folder where file names equal player names.

## Acceptance criteria
- Placeholder files (empty) are shown as "no portrait yet".
- Conversion errors give readable messages; originals are backed up.
- Document the known limitation: multi-player screens such as team select show the grey silhouette (see GUI_PLAN decision 2026-10-29).
