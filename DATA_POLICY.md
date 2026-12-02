# Data Policy

This repository adheres to strict data hygiene standards to respect intellectual property, prevent unauthorized redistribution of copyrighted or proprietary material, and ensure safe operation.

---

## 1. What May NEVER Be Committed

The following files and patterns are denylisted and must never be committed to the repository:

- **EA Game Data & Dumps**: Save files (`Roster*`, `roster.db`, `*.sfo`, `param.sfo`), decrypted memory/database dumps (`ea.txt`, `ea_attr_extra.txt`), or tables dumped directly from the game.
- **Player Ratings from EA or Scraped Sites**: Official EA rating databases (`ea300.txt`), commercial rating scrapers (`nhlratings.txt`, `ovr_manual.txt`), or identical reproductions of proprietary formulas.
- **Portraits & Assets**: Game DDS files (`*.dds`), texture overrides, headshots extracted from EA or console packages.
- **Unlicensed Third-Party Scrapes**: Bulk scraped datasets without explicit open-redistribution licenses (e.g., `ahl_rosters.txt`, `dfo_lines.py`).
- **Personal/Backup Files**: User save copies, `RosterBackups/`, `*.bak*`, `user/` directories, or emulator binaries.

---

## 2. What MAY Be Committed

- **Original Code & Tooling**: Python scripts, HTML/CSS/JavaScript source code, tests, documentation, and configuration templates.
- **Original Descriptions & Research**: Text, explanations, and reverse-engineering notes written in our own words (e.g., X-Factor hover explanations, line slot definitions).
- **Curated Schema & Mapping Heuristics**: Structural metadata, field names/tags, team tri-codes, league registries, and manual structural mapping files (e.g., `prospect_countries.txt`).
- **Generator Scripts**: Automated tools that fetch or compute data on demand from public APIs, rather than the static cached dumps.

---

## 3. Share & Export Packages

The tool includes an export package feature (`ops.export_package`) for sharing edited roster creations with users.

When generating or distributing export packages:
- **Allowed**: User-created or modified roster save data intended for export to the user's game slot, along with instructions and installer scripts.
- **Forbidden**: Bundling proprietary game binaries, copyrighted artwork/portraits, or non-redistributable third-party databases.
- The exporter must only package the targeted slot and clean installation metadata.
