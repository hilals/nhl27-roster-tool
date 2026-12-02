---
id: 02
title: CI: GitHub Actions running lint and tests
milestone: M0 Foundations
labels: area:testing, type:chore, good-first-agent-task
depends: 01
---

## Scope
- `.github/workflows/ci.yml`: Python 3.11 on `ubuntu-latest` and `windows-latest`; install `requirements-dev.txt`; run `ruff check` (config permissive at first) and `python -m pytest`.
- Add a job that fails if any file matching the **data-hygiene denylist** from {#05} is tracked.

## Acceptance criteria
- Green check on a PR; red on a deliberately broken test.
- Workflow runtime under 3 minutes.
