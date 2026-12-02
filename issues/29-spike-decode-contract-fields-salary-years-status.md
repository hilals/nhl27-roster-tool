---
id: 29
title: Spike: decode contract fields (salary, years, status)
milestone: M4 Editing quality of life
labels: spike, area:data, type:research
depends: 
---

## Goal
Find where contract data lives in the save so the editor can show/edit it. Use the same test-slot diff method as {#16}. Output `docs/contracts.md` and a read-only display first; editing only after verifying in game.

## Acceptance criteria
Field map (table, field tag, bits, meaning, range) for salary, term, NMC/NTC if present, UFA/RFA state; tested on at least 10 players.
