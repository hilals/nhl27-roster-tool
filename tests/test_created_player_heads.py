"""Created players get a real NHL 27 head, and a portrait upload leaves the face alone.

Earlier versions gave created players head 60019 / 60111 (pPaD = CbNl) and blanked the face shape, to force the
silhouette portrait its emulator could replace. NHL 27 has no head under those ids, so created players showed no face
in game (reported on Discord, 2026-12-08). Measured on Custom Roster 2: scanned players have their own head id below
100000, everyone else a generic head from 100000 up that many players share.
"""
import base64
import os

import pytest

import model
import newplayers
import ops
from test_portrait_library import fake_dds, make_model


class HeadDB:
    """Just enough of a save for generic_head: players with pPaD / CbNl / Lelh / wBIz."""

    def __init__(self, players, fields=('pPaD', 'CbNl', 'Lelh', 'wBIz')):
        self.p = [dict(x) for x in players]
        self.pf = {f: None for f in fields}
        self.P = type('P', (), {'n': len(players)})()

    def player_get(self, i, tag):
        return self.p[i].get(tag, 0)

    def player_put(self, i, tag, v):
        self.p[i][tag] = v


def _player(head, nat=0, w=0):
    return {'pPaD': head, 'CbNl': head, 'Lelh': nat, 'wBIz': w}


def test_picks_a_generic_head_of_his_country():
    d = HeadDB([_player(9857), _player(100003, 69), _player(100040, 69), _player(100175, 0), _player(0),
                _player(60019, 69, w=56000)])
    h = newplayers.generic_head(d, 5, nat=69)
    assert h in (100003, 100040)                      # a Swede's generic head: not a scan, a mascot or a Canadian's
    assert d.p[5]['pPaD'] == d.p[5]['CbNl'] == h


def test_any_generic_head_without_a_country_match():
    d = HeadDB([_player(9857, 69), _player(100175, 0), _player(60019, 69, w=56000)])
    assert newplayers.generic_head(d, 2, nat=69) == 100175   # no Swede has a generic head: any generic one
    assert newplayers.generic_head(d, 2) == 100175


def test_the_pick_follows_the_game_id():
    heads = [100000 + k for k in range(10)]
    d = HeadDB([_player(h) for h in heads] + [_player(60019, w=56000), _player(60019, w=56001)])
    a, b = newplayers.generic_head(d, 10), newplayers.generic_head(d, 11)
    assert a != b                                     # two created players don't share one face
    assert newplayers.generic_head(d, 10) == a        # and the same player always gets the same head


def test_never_a_womens_head():
    # heads from 110000 up are the women's generic heads (women's national teams, PWHL); a Swedish pool had 17 of 144
    d = HeadDB([_player(110051, 69), _player(110058, 69), _player(100175, 0), _player(60019, 69, w=56000)])
    assert newplayers.generic_head(d, 3, nat=69) == 100175   # no Swedish men's head: any men's head, never a woman's
    d = HeadDB([_player(110000 + k, 69) for k in range(20)] + [_player(100003, 69), _player(60019, 69, w=56000)])
    assert newplayers.generic_head(d, 21, nat=69) == 100003
    d = HeadDB([_player(110051, 69), _player(60019, 69, w=56000)])
    assert newplayers.generic_head(d, 1, nat=69) is None and d.p[1]['pPaD'] == 60019


def test_fix_old_heads_repairs_only_the_old_ones():
    d = HeadDB([_player(9857, 69), _player(100003, 69), _player(100175, 0), _player(60019, 69, w=56000),
                _player(60111, 0, w=56001), _player(0)])
    assert newplayers.fix_old_heads(d) == 2
    assert d.p[3]['pPaD'] == d.p[3]['CbNl'] == 100003            # the Swede gets the Swedish generic head
    assert d.p[4]['pPaD'] == d.p[4]['CbNl'] == 100175            # the Canadian goalie the Canadian one
    assert [x['pPaD'] for x in d.p[:3]] + [d.p[5]['pPaD']] == [9857, 100003, 100175, 0]
    assert newplayers.fix_old_heads(d) == 0


def test_old_heads_lists_the_faceless_players():
    d = HeadDB([_player(9857), _player(60019, w=56000), _player(100003), _player(60111, w=56001)])
    assert newplayers.old_heads(d) == [1, 3]
    assert newplayers.old_heads(HeadDB([_player(60019)], fields=('Lelh', 'wBIz'))) == []


def test_real_save_the_model_counts_the_faceless_players(real_save):
    m = _model(real_save)
    assert m.faceless == len(newplayers.old_heads(m.d))


def test_nothing_changes_without_heads():
    d = HeadDB([_player(9857), _player(60019, w=56000)])
    assert newplayers.generic_head(d, 1) is None and d.p[1]['pPaD'] == 60019
    d = HeadDB([_player(100003), _player(60019, w=56000)], fields=('Lelh', 'wBIz'))
    assert newplayers.generic_head(d, 1) is None and d.p[1]['pPaD'] == 60019


@pytest.fixture
def port_dir(tmp_path):
    original = model.PORT_DIR
    model.PORT_DIR = str(tmp_path / 'portraits')
    yield model.PORT_DIR
    model.PORT_DIR = original


def test_portrait_upload_writes_no_player_field(port_dir):
    # fwFd 0 is what 7,232 real players carry; the old code then wrote head 60019 and blanked the face. The fake save
    # has no player_put, so any write to the player would fail here.
    m = make_model([{'wBIz': 4321, 'fwFd': 0, 'pPaD': 100040, 'CbNl': 100040}], names=[('Connor', 'McDavid')])
    msg = ops.portrait_set(m, 0, base64.b64encode(fake_dds()).decode())
    assert 'Portrait saved for Connor McDavid' in msg
    assert os.path.isfile(os.path.join(port_dir, '4321.dds'))


def _model(real_save):
    model.SAVES = os.path.dirname(real_save)
    return model.Model(os.path.basename(real_save))


@pytest.mark.parametrize('pos', ['C', 'LD', 'G'])
def test_real_save_created_players_get_a_head_of_their_country(real_save, pos):
    m = _model(real_save); d = m.d
    sweden = ops.national.COUNTRIES['Sweden']
    newp, _ = ops.create_free_agent(m, {'first': 'Test', 'last': 'Huvud' + pos, 'pos': pos, 'dob': '2008-01-01',
                                        'ovr': 62, 'role': 4 if pos != 'G' else 5, 'pot': 'MED', 'country': str(sweden)})
    h = d.player_get(newp, 'pPaD')
    assert newplayers.GENERIC_HEAD <= h < newplayers.WOMEN_HEAD and d.player_get(newp, 'CbNl') == h
    assert any(d.player_get(i, 'pPaD') == h and d.player_get(i, 'Lelh') == sweden
               for i in range(d.P.n) if i != newp and m.names[i][1])


def _plant_old_heads(d):
    """Give the test save's created players the heads earlier versions wrote (the test slot was repaired already)."""
    made = [i for i in range(d.P.n) if d.player_get(i, 'wBIz') >= 56500 and d.player_get(i, 'dXSB') != 0][:6]
    for i in made:
        for t in newplayers.HEAD_TAGS: d.player_put(i, t, newplayers.OLD_HEADS[0])
    return made


def test_real_save_old_heads_are_repaired_and_nobody_else_changes(real_save):
    m = _model(real_save); d = m.d
    _plant_old_heads(d)
    before = [(d.player_get(i, 'pPaD'), d.player_get(i, 'CbNl')) for i in range(d.P.n)]
    old = [i for i, (h, _) in enumerate(before) if h in newplayers.OLD_HEADS]
    assert old and all(d.player_get(i, 'wBIz') >= 56000 for i in old)   # only players the tool created have them
    assert newplayers.fix_old_heads(d) == len(old)
    for i in range(d.P.n):
        h = d.player_get(i, 'pPaD')
        assert d.player_get(i, 'CbNl') == h
        if i in old:
            assert newplayers.GENERIC_HEAD <= h < newplayers.WOMEN_HEAD
        else:
            assert (h, h) == before[i]
    assert newplayers.fix_old_heads(d) == 0
