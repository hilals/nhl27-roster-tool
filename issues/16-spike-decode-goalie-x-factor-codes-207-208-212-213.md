---
id: 16
title: Spike: decode goalie X-Factor codes (207/208/212/213) and verify the rest
milestone: M2 X-Factor and info UX
labels: spike, area:xfactor, type:research
depends: 
---

## Goal
The tool currently shows goalie abilities as raw codes. Identify what each code is, and verify the skater codes too.

## Method
Use a test slot (RC5/RC6 only): set a known ability on a test player in-game, save, diff the save against the previous one (the repo has diff helpers in `tool/`), record the code. Repeat per ability. Never modify the Main slot for experiments.

## Acceptance criteria
- Table `code -> name` for all goalie abilities, added to `data/xfactors.json` ({#14}).
- Notes on any ability that has multiple codes or tiers.
