---
id: 33
title: In-game verification checklist and results log
milestone: M5 Packaging and release
labels: area:testing, docs
depends: 
---

## Scope
Create `docs/verification.md`: a repeatable checklist run in the emulator on a test slot (RC5/RC6) for each release: roster loads; new player appears with portrait placeholder; lines show after edit (NHL, AHL, one other league); moves persist after a game; X-Factor edit takes effect. Add a table to record date, build and result per item. Link it from every PR touching save writes.

## Acceptance criteria
Checklist exists, was executed once by the maintainer, and open failures are filed as bugs. Known open items to include: Mitchell/Melanson affiliation, Texas AHL lines, Joe Fleming position.
