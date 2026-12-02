---
id: 31
title: Help page and diagnostics bundle
milestone: M5 Packaging and release
labels: area:frontend, type:feature
depends: 04
---

## Scope
In-app Help (feature overview, glossary: slots, roster rows, line slots, X-Factors) and a "Create diagnostics" button that writes a zip with versions, config (paths with the user name redacted), the last 200 log lines and tool self-test results. **No save data** in the bundle.

## Acceptance criteria
Bundle contents listed to the user before saving; reviewed by a test that greps for the Windows user name.
