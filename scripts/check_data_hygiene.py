#!/usr/bin/env python3
"""Check repository tracked files against data hygiene and data policy rules.

Fails (exit code 1) if any denylisted file, EA game data dump, save file, portrait,
config file, backup file, or unlicensed scraped dataset is tracked in git, or if
any tracked file exceeds 5 MB. Used in CI and local checks.
See DATA_POLICY.md and data/README.md.
"""

import os
import re
import subprocess
import sys
from typing import Dict, List, Optional, Tuple

MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB maximum allowed file size

# Patterns and exact relative paths (normalized with forward slashes)
DENYLIST_PATTERNS = [
    # Local config with user/host paths
    (r"(^|/)config\.json$", "Local configuration file containing user paths (config.json)"),

    # Backups (*.bak*)
    (r"(^|/)[^/]*\.bak[^/]*($|/)", "Backup file or directory (*.bak*)"),

    # Roster backups and emulator user directories
    (r"(^|/)RosterBackups($|/)", "Roster backup directory (RosterBackups/)"),
    (r"(^|/)user($|/)", "Emulator user directory (user/)"),

    # EA Game save slot directories and save files (RosterCustom*, roster.db, param.sfo)
    (r"(^|/)RosterCustom[^/]*($|/)", "EA save slot directory or file (RosterCustom*)"),
    (r"(^|/)(roster\.db|param\.sfo)$", "EA save database or param.sfo file"),
    (r"\.(sfo|dds)$", "Game metadata (.sfo) or texture/portrait (.dds) file"),
    # NHL 27 / PS5 (Faceoff): save folder, PS5 save metadata, decoded databases
    (r"(^|/)_SaveData($|/)", "Faceoff save directory (_SaveData/)"),
    (r"(^|/)(param|blocks)\.bin$", "PS5 save metadata (param.bin / blocks.bin)"),
    (r"(^|/)(Profile|BeAPro)\d+($|/)", "EA save slot directory (Profile* / BeAPro*)"),
    (r"\.db$", "Decoded save database (*.db)"),

    # EA-derived dumps and proprietary ratings
    (r"^data/ea\.txt$", "EA raw player attribute dump"),
    (r"^data/ea300\.txt$", "EA top 300 ratings scrape"),
    (r"^data/ea_attr_extra\.txt$", "EA attribute arrays dump"),
    (r"^data/decode_round2\.json$", "Raw save reverse-engineering dump"),

    # Unlicensed third-party scrapes
    (r"^data/ahl_rosters\.txt$", "Scraped AHL roster dataset (statscrew.com)"),
    (r"^data/dfo_lines\.py$", "Scraped Daily Faceoff lines snapshot"),
    (r"^data/nhlratings\.txt$", "Scraped ratings dataset (nhlratings.net)"),
    (r"^data/ovr_manual\.txt$", "Scraped ratings/attributes dataset (nhlratings.net)"),

    # Dynamic API caches and local execution logs (must not be committed)
    (r"^data/api32\.txt(\.prev|\.new)?$", "Dynamic NHL API cache"),
    (r"^data/api32_hands\.json$", "Dynamic NHL API player hands cache"),
    (r"^data/api32_bios\.json$", "Cached NHL API player draft/country data"),
    (r"^data/api9\.txt$", "Obsolete API test dump"),
    (r"^data/bio\.txt$", "Cached NHL API player bio data"),
    (r"^data/draft_picks\.txt$", "Cached NHL API draft picks"),
    (r"^data/mtl\.txt$", "Obsolete API test dump"),
    (r"^data/prospects\.txt$", "Cached NHL API prospects pool"),
    (r"^data/prospects_report\.txt$", "Script execution log"),
    (r"^data/dfo_cache\.json$", "Cached Daily Faceoff scrape"),
    (r"^data/teamsel_log\.txt$", "Diagnostic emulator log"),
    (r"^data/ratings_override\.csv$", "User-local ratings override for sync-created players (issue #21)"),
    (r"^data/links\.json$", "User-local sync name links for search-and-link (issue #20)"),
    (r"^data/my_ratings\.json(\.new)?$", "User-local saved player cards, My ratings (issue 14)"),
]


def normalize_path(path: str) -> str:
    """Normalize file path to unix-style relative path without leading slash/dot."""
    p = path.replace("\\", "/").strip()
    if p.startswith("./"):
        p = p[2:]
    return p.lstrip("/")


def find_violations(
    paths: List[str],
    repo_root: Optional[str] = None,
    file_sizes: Optional[Dict[str, int]] = None,
) -> List[Tuple[str, str]]:
    """Inspect a list of relative paths and return [(path, reason), ...] for any violations.

    Checks:
      1. Pattern denylist (saves, portraits, backups, user/, config.json, scraped datasets).
      2. File size limit (> 5 MB).
    """
    violations = []
    for path in paths:
        norm = normalize_path(path)

        # 1. Check denylist pattern matches
        matched = False
        for pattern, reason in DENYLIST_PATTERNS:
            if re.search(pattern, norm, re.IGNORECASE):
                violations.append((norm, reason))
                matched = True
                break

        # 2. Check file size limit (> 5 MB)
        size = None
        if file_sizes and norm in file_sizes:
            size = file_sizes[norm]
        elif repo_root:
            full_path = os.path.join(repo_root, norm)
            if os.path.isfile(full_path):
                try:
                    size = os.path.getsize(full_path)
                except OSError:
                    pass

        if size is not None and size > MAX_FILE_SIZE_BYTES:
            size_mb = size / (1024 * 1024)
            violations.append(
                (norm, f"File size ({size_mb:.2f} MB) exceeds maximum allowed size of 5 MB")
            )

    return violations


def get_git_tracked_files(repo_root: str = ".") -> List[str]:
    """Retrieve list of files tracked by git."""
    try:
        res = subprocess.run(
            ["git", "ls-files"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=True,
        )
        return [f.strip() for f in res.stdout.splitlines() if f.strip()]
    except Exception as e:
        print(f"Error executing git ls-files: {e}", file=sys.stderr)
        return []


def main() -> int:
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    files = get_git_tracked_files(repo_root)

    if not files:
        print("Warning: no files found via git ls-files (not a git repo or empty).", file=sys.stderr)
        return 1

    violations = find_violations(files, repo_root=repo_root)

    if violations:
        print("=" * 70, file=sys.stderr)
        print("DATA HYGIENE VIOLATION: Denylisted files tracked in git!", file=sys.stderr)
        print("See DATA_POLICY.md and data/README.md for guidelines.", file=sys.stderr)
        print("=" * 70, file=sys.stderr)
        for path, reason in violations:
            print(f"  - {path}: {reason}", file=sys.stderr)
        print("=" * 70, file=sys.stderr)
        print(f"Total violations: {len(violations)}", file=sys.stderr)
        return 1

    print("Data hygiene check passed: no denylisted files tracked.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
