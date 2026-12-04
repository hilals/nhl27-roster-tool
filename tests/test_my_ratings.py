"""My ratings list (issue 14): Remember saves a player's whole card in a local file, the list finds him again by name and
birth year, Apply puts the card back through the normal editor path, Forget removes him, and a player a sync creates gets
his card from the list. Made-up players in a stand-in model; the last test needs a real test save (a copy is used)."""
import json
import os
import sys
import types

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(_HERE), "tool"))
sys.path.insert(0, os.path.join(os.path.dirname(_HERE), "tool", "gui"))

from ops import myratings

ROLES_G = {1: 'Franchise', 2: 'Elite', 3: 'Starter', 4: 'Fringe Starter', 5: 'Backup'}


class Card:
    """A player in the stand-in model."""
    def __init__(self, first, last, born, kind='G', ovr=80, role=2, pot='MED', team='MTL'):
        self.first, self.last, self.born, self.kind, self.team = first, last, born, kind, team
        self.ovr, self.role, self.pot = ovr, role, pot
        self.attrs = {'agility': 80, 'angles': 78, 'vision': 82}
        self.xf = []


class FakeModel:
    """Just what myratings reads and the editor's edit() path writes."""
    def __init__(self, cards):
        self.c = cards
        self.names = {i: (c.first, c.last) for i, c in enumerate(cards)}
        self.d = types.SimpleNamespace(player_get=lambda i, tag: cards[i].born - 1900 if tag == 'qFnd' else 0,
                                       P=types.SimpleNamespace(n=len(cards)))
        self.edits = []

    def rows(self, i): return (self.c[i].kind, i)

    def summary(self, i): return {'team': self.c[i].team, 'ovr': self.c[i].ovr}

    def detail(self, i):
        c = self.c[i]
        return {'first': c.first, 'last': c.last, 'kind': c.kind, 'pos': 'G', 'team': c.team, 'ovr': c.ovr, 'role': c.role,
                'pot': c.pot, 'attrs': dict(c.attrs), 'xf': list(c.xf), 'xf_supported': True, 'role_labels': ROLES_G}

    def edit(self, i, ch):
        c = self.c[i]; self.edits.append((i, ch))
        if 'role' in ch and ch['role'] not in ROLES_G: raise ValueError('that role is not valid for this player type')
        c.attrs.update(ch.get('attrs', {})); c.ovr = ch.get('ovr', c.ovr); c.role = ch.get('role', c.role)
        c.pot = ch.get('pot', c.pot); c.xf = list(ch.get('xf', c.xf))
        return ['edited']


@pytest.fixture
def path(tmp_path, monkeypatch):
    p = str(tmp_path / 'my_ratings.json')
    monkeypatch.setattr(myratings, 'PATH', p)
    return p


def fowler():
    return Card('Jacob', 'Fowler', 2004)


def test_remember_saves_the_whole_card_and_the_player_page_shows_it(path):
    m = FakeModel([fowler(), Card('Cam', 'Fowler', 1991, kind='S', team='STL')])
    m.c[0].ovr, m.c[0].role, m.c[0].pot = 86, 1, 'HIGH'; m.c[0].attrs['vision'] = 90; m.c[0].xf = [{'code': 3, 'level': 2}]
    e = myratings.remember(m, 0)
    saved = json.load(open(path, encoding='utf8'))['players']
    assert len(saved) == 1 and saved[0] == e
    assert (e['name'], e['born'], e['kind'], e['ovr'], e['role'], e['pot']) == ('Jacob Fowler', 2004, 'G', 86, 1, 'HIGH')
    assert e['attrs']['vision'] == 90 and e['xf'] == [{'code': 3, 'level': 2}]
    assert myratings.status(m, 0) == {'key': 'jacobfowler|2004', 'saved': e['saved'], 'same': True, 'diff': []}
    assert myratings.status(m, 1) is None                          # Cam Fowler is not in the list


def test_a_fresh_roster_brings_back_old_ratings_and_apply_puts_the_card_back(path):
    m = FakeModel([fowler()])
    m.c[0].ovr, m.c[0].role, m.c[0].pot = 86, 1, 'HIGH'; m.c[0].attrs['vision'] = 90
    myratings.remember(m, 0)
    fresh = FakeModel([Card('Other', 'Guy', 1999), fowler()])     # new roster: he is player 1 now, with EA's card
    p = myratings.preview(fresh)
    row = p['rows'][0]
    assert p['counts'] == {'differs': 1, 'same': 0, 'missing': 0}
    assert row['state'] == 'differs' and row['id'] == 1
    assert row['diff'] == ['overall 80 → 86', 'potential MED → HIGH', 'role Elite → Franchise', '1 attribute']
    a = myratings.apply(fresh, [row['key']])
    assert a == {'applied': 1, 'lines': ['Jacob Fowler: overall 80 → 86, potential MED → HIGH, role Elite → Franchise, 1 attribute.'], 'failed': []}
    c = fresh.c[1]
    assert (c.ovr, c.role, c.pot, c.attrs['vision']) == (86, 1, 'HIGH', 90)
    assert myratings.preview(fresh)['counts'] == {'differs': 0, 'same': 1, 'missing': 0}
    assert myratings.apply(fresh, [row['key']])['applied'] == 0      # nothing left to do


def test_the_player_is_found_by_name_and_birth_year_only(path):
    m = FakeModel([fowler()]); myratings.remember(m, 0)
    k = 'jacobfowler|2004'
    assert myratings.find(FakeModel([Card('Jacob', 'Fowler', 2005)]), myratings.load()[k])[0] == 0   # a year off: still him
    assert myratings.find(FakeModel([Card('Jacob', 'Fowler', 1980)]), myratings.load()[k]) == (None, 'not in this roster')
    assert myratings.find(FakeModel([Card('Jacob', 'Fowler', 2004, kind='S')]), myratings.load()[k])[0] is None   # a skater
    two = FakeModel([Card('Jacob', 'Fowler', 2003), Card('Jacob', 'Fowler', 2005)])
    assert myratings.find(two, myratings.load()[k]) == (None, 'more than one player in this roster has that name and age')
    assert myratings.find(FakeModel([Card('Jacob', 'Fowler', 2003), Card('Jácob', 'FOWLER', 2004)]), myratings.load()[k])[0] == 1


def test_forget_removes_him_and_not_found_players_are_reported(path):
    m = FakeModel([fowler()]); myratings.remember(m, 0)
    p = myratings.preview(FakeModel([Card('Other', 'Guy', 1999)]))
    assert p['rows'][0]['state'] == 'missing' and p['rows'][0]['reason'] == 'not in this roster'
    assert myratings.apply(FakeModel([Card('Other', 'Guy', 1999)]), ['jacobfowler|2004'])['failed'] == ['Jacob Fowler: not in this roster']
    assert myratings.forget(m, 0) is True and myratings.load() == {}
    assert myratings.forget(k='jacobfowler|2004') is False


def test_a_damaged_file_is_reported_and_never_overwritten(path):
    open(path, 'w', encoding='utf8').write('{not json')
    m = FakeModel([fowler()])
    with pytest.raises(ValueError, match='could not be read'):
        myratings.preview(m)
    with pytest.raises(ValueError):
        myratings.remember(m, 0)
    assert open(path, encoding='utf8').read() == '{not json'
    assert myratings.status(m, 0) is None                          # the player page still opens


def test_a_player_a_sync_creates_gets_his_card_from_the_list(path):
    m = FakeModel([fowler()]); m.c[0].ovr = 86; m.c[0].role = 1; myratings.remember(m, 0)
    new = FakeModel([Card('Jacob', 'Fowler', 2004, ovr=68, role=5)])
    assert myratings.apply_new(new, 0) == ' Card from your ratings list (overall 86).'
    assert (new.c[0].ovr, new.c[0].role) == (86, 1)
    assert myratings.apply_new(FakeModel([Card('Some', 'Body', 2004)]), 0) == ''


def test_the_list_is_never_committed():
    sys.path.insert(0, os.path.join(os.path.dirname(_HERE), 'scripts'))
    import check_data_hygiene as chk
    assert chk.find_violations(['data/my_ratings.json'])


def test_on_a_real_save_remember_then_apply_restores_the_card(real_save, monkeypatch, path):
    import model
    monkeypatch.setattr(model, 'SAVES', os.path.dirname(real_save))
    m = model.Model(os.path.basename(real_save))
    i = next(p for p in range(m.d.P.n) if m.rows(p)[0] == 'G' and 1 <= m.d.player_get(p, 'dXSB') <= 32 and m.names[p][1])
    before = m.detail(i)
    k0 = next(iter(before['attrs']))
    m.edit(i, {'ovr': min(99, before['ovr'] + 5), 'pot': 'HIGH', 'role': 1, 'attrs': {k0: min(99, before['attrs'][k0] + 7)}})
    tuned = m.detail(i)
    myratings.remember(m, i)
    m.revert(i)                                                    # "a fresh roster": back to the save's card
    assert m.detail(i)['ovr'] == before['ovr']
    r = myratings.preview(m)['rows'][0]
    assert r['state'] == 'differs' and r['id'] == i
    m.journal.begin('edit'); a = myratings.apply(m, [r['key']]); m.journal.commit()
    after = m.detail(i)
    assert a['applied'] == 1 and not a['failed']
    assert (after['ovr'], after['pot'], after['role'], after['attrs']) == (tuned['ovr'], tuned['pot'], tuned['role'], tuned['attrs'])
    assert after['my_rating']['same'] is True
