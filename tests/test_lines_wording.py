"""The lines check in plain words: slot names instead of column tags, and who holds a doubled spot."""
import lineup
import slotmap


def test_slot_names():
    assert lineup.slot_name(lineup.F_TAGS[4]) == 'Line 2 centre'
    assert lineup.slot_name(lineup.D_TAGS[0]) == 'Defence pair 1 left D'
    assert lineup.slot_name(lineup.MODE['PP2'][2][0]) == 'Power play, line 2: centre'
    assert lineup.slot_name(lineup.MODE['SO'][2][1]) == 'Shootout shooter 2'
    assert lineup.slot_name(slotmap.G_TAGS[0]) == 'Starting goalie'
    assert 'hidden slot' in lineup.slot_name(slotmap.OTHER_TAGS[0])


def test_spots_held_by_nobody():
    (msg, slots), = lineup.describe_bad({lineup.F_TAGS[4]: [], lineup.MODE['PP2'][2][0]: []}, lambda r: None)
    assert msg == '2 line spots are held by nobody, so the game has no player there'
    assert slots == ['Line 2 centre', 'Power play, line 2: centre']


def test_one_row_holding_a_copy_of_other_players_spots():
    """Ottawa in the shipped roster: one row (Rasmus Ekstrom's) is the second holder of every doubled spot."""
    who = {1: 'Tim Stutzle', 2: 'Jake Sanderson', 9: 'Rasmus Ekstrom'}.get
    holders = {lineup.F_TAGS[0]: [1, 9], lineup.D_TAGS[0]: [2, 9], slotmap.G_TAGS[0]: [9, 3]}
    (msg, slots), = lineup.describe_bad(holders, who)
    assert msg == ("Rasmus Ekstrom's roster row has a copy of 3 of this team's line spots, so each of them is claimed twice. "
                   "The team's own players hold them too: Jake Sanderson, Tim Stutzle, an empty roster row")
    assert slots == ['Line 1 left wing', 'Defence pair 1 left D', 'Starting goalie']


def test_an_empty_row_holding_the_copy():
    holders = {lineup.F_TAGS[0]: [1, 9], lineup.F_TAGS[1]: [2, 9]}
    (msg, _), = lineup.describe_bad(holders, {1: 'A', 2: 'B'}.get)
    assert msg.startswith("An empty roster row has a copy of 2 of this team's line spots") and msg.endswith('hold them too: A, B')


def test_doubled_spots_without_a_common_row_name_both_holders():
    holders = {lineup.F_TAGS[0]: [1, 2], lineup.F_TAGS[1]: [3, 4]}
    (msg, slots), = lineup.describe_bad(holders, {1: 'A', 2: 'B', 3: 'C'}.get)
    assert msg == '2 line spots are held by two or more players at once'
    assert slots == ['Line 1 left wing (A and B)', 'Line 1 centre (C and an empty roster row)']
