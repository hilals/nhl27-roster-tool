"""Structural + bulk operations for the roster GUI, split into focused modules (issue #3).
All of them work on the open Model in memory (like edits); nothing is written until Save. Discard reloads the slot from disk.

The package re-exports every public name of the old single ops.py, so `import ops` and
`ops.<name>` keep working unchanged (server.py needed no modification). Submodules:
common (bootstrap + shared helpers), numbers (jersey numbers), myratings (the user's own saved cards), national (replace
players on national teams), players, portraits, transfers, lines, linescheck, sync_ops, bulk, patches, package, offseason.
"""
from . import common, numbers, myratings, players, portraits, transfers, lines, linescheck, sync_ops, bulk, patches, package, offseason, national
from .common import _label
from .lines import lines_state, set_lines, SLOT_LABELS
from .linescheck import lines_check, lines_repair_preview, lines_repair, lines_repair_all, spots_repair_preview, spots_repair
from .players import create, create_free_agent, release, retire, autofix, park, export_csv, import_csv
from .portraits import (portrait_info, portrait_png, portrait_set, portrait_remove,
                        _validate_portrait_dds, _lib_resolve,
                        portrait_library, portrait_set_file, portrait_file_remove,
                        portrait_lib_remove, portrait_relink, portrait_placeholder, portrait_match)
from .transfers import trade, replace, move_to, move_preview, plan_move, roster_spot_candidates, roster_spot_preview, roster_spot
from .sync_ops import refresh_real_rosters, real_rosters, realcheck, create_missing, draft_fix, apply_moves, apply_releases, dfo_preview, dfo_team, dfo_apply, ahl_preview, ahl_apply, API_TXT, HANDS_JSON, sync_source_info, sync_preview, sync_apply, sync_link_search
from .bulk import bulk_edit, BULK_OPS, BULK_ATTRS
from .patches import export_patch, preview_patch, apply_patch, _validate_patch, PATCH_FORMAT
from .package import export_package
from .offseason import (STEPS as OFFSEASON_STEPS,
                        offseason_age_preview, offseason_age_apply,
                        offseason_retire_preview, offseason_retire_apply,
                        offseason_draft_preview, offseason_draft_apply,
                        offseason_assign_preview, offseason_assign_apply,
                        offseason_unsigned_preview, offseason_unsigned_apply,
                        offseason_fill_preview, offseason_fill_apply)

__all__ = [
    'create', 'create_free_agent', 'release', 'retire', 'autofix', 'park', 'export_csv', 'import_csv',
    'portrait_info', 'portrait_png', 'portrait_set', 'portrait_remove',
    'portrait_library', 'portrait_set_file', 'portrait_file_remove', 'portrait_lib_remove',
    'portrait_relink', 'portrait_placeholder', 'portrait_match',
    'trade', 'replace',
    'move_to', 'move_preview', 'plan_move', 'roster_spot_candidates', 'roster_spot_preview', 'roster_spot',
    'lines_state', 'set_lines', 'SLOT_LABELS',
    'lines_check', 'lines_repair_preview', 'lines_repair', 'lines_repair_all', 'spots_repair_preview', 'spots_repair',
    'refresh_real_rosters', 'real_rosters', 'realcheck', 'create_missing', 'draft_fix', 'apply_moves', 'apply_releases',
    'dfo_preview', 'dfo_team', 'dfo_apply', 'ahl_preview', 'ahl_apply', 'API_TXT', 'HANDS_JSON',
    'sync_source_info', 'sync_preview', 'sync_apply', 'sync_link_search',
    'bulk_edit', 'BULK_OPS', 'BULK_ATTRS',
    'export_patch', 'preview_patch', 'apply_patch', 'PATCH_FORMAT',
    'export_package',
    'OFFSEASON_STEPS',
    'offseason_age_preview', 'offseason_age_apply',
    'offseason_retire_preview', 'offseason_retire_apply',
    'offseason_draft_preview', 'offseason_draft_apply',
    'offseason_assign_preview', 'offseason_assign_apply',
    'offseason_unsigned_preview', 'offseason_unsigned_apply',
    'offseason_fill_preview', 'offseason_fill_apply',
]

