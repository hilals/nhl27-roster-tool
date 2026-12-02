"""Sanity checks on the decoded slot map (tool/slotmap.py).

The tags were decoded from the game's own line screens, so a typo or a tag used
in two places would silently corrupt line edits; these checks catch that.
plan item 01.
"""
import slotmap


def all_tags():
    return [tag for _, _, _, tags in slotmap.MODES for tag in tags] + list(slotmap.G_TAGS) + list(slotmap.OTHER_TAGS)


def test_all_tags_are_four_char_strings():
    tags = all_tags()
    assert tags, "slotmap has no tags at all"
    for tag in tags:
        assert isinstance(tag, str) and len(tag) == 4, f"tag is not a 4-character string: {tag!r}"


def test_no_tag_is_used_twice():
    tags = all_tags()
    dupes = sorted({t for t in tags if tags.count(t) > 1})
    assert not dupes, f"tags used in more than one place: {dupes}"


def test_slot_name_lists_match_tag_lists():
    for key, label, names, tags in slotmap.MODES:
        assert len(names) == len(tags), f"{key} ({label}): {len(names)} slot names vs {len(tags)} tags"


def test_mode_keys_are_unique():
    keys = [key for key, _, _, _ in slotmap.MODES]
    dupes = sorted({k for k in keys if keys.count(k) > 1})
    assert not dupes, f"duplicate mode keys: {dupes}"
