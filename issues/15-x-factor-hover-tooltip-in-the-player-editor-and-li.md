---
id: 15
title: X-Factor hover tooltip in the player editor and lists
milestone: M2 X-Factor and info UX
labels: area:frontend, area:xfactor, type:feature
depends: 14, 04
---

## Scope
- Tooltip on hover **and** keyboard focus (accessible) for X-Factor chips in: player editor, team roster tables, search results ({#34}), compare view ({#25}).
- Tooltip shows name, tier, who it applies to, description; touch devices: tap to toggle.
- X-Factor picker in the editor shows the same description beside each option.

## Acceptance criteria
- Works with no network and no extra libraries.
- Does not clip at window edges; no layout shift.
- Screenshot of each placement in the PR.
