"""Ratings policy for players a sync adds or changes (issue #21, signed off 2026-11-08;
implemented here for issue #19, plan item 19).

Part A - existing players: a sync must NEVER touch the ratings / role / potential /
X-Factors of a player who already exists in the save. The changesets simply never carry
rating writes for existing players, and the apply path additionally proves it with
`snapshot_ratings` / `check_ratings_unchanged` (a byte snapshot of the rating tables
taken before the sync, compared after).

Part B - players a sync creates: placeholder ratings from the signed-off formula
(league base + age adjustment, clamped 40..99), with explicit local data winning in
this priority order (highest first):

1. the user's own `data/ratings_override.csv` (`Full Name|ovr[,role][,pot]` per line);
2. ratings the source itself publishes (`SrcPlayer.ratings`, a reserved hook - no
   current source fills it);
3. the user's local EA tables (`data/ea300.txt`, `data/nhlratings.txt`);
4. the formula above.

Created players never get X-Factors (the creation path zeros the ability slots, and a
sync cannot know them): the dicts returned by `for_new_player()` deliberately carry no
X-Factor data. All the data files are local-only and never committed (DATA_POLICY.md);
the formula tables below are our own and committable.
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from dfo_match import norm   # shared normalisation (accents, punctuation, case)

# The game era the ratings scale is calibrated for: the same 2026 baseline the
# existing create_missing / ahl_apply age tables use (issue #21 worked examples).
ERA_YEAR = 2026

# Signed-off v1 starting values (docs/ratings-policy.md section 4). They are meant to
# be calibrated by the first RC5/RC6 in-game run (#33): if the created minor-league
# players look systematically off-scale next to their in-game teammates, adjust here.
LEAGUE_BASE = {
    'nhl':   {'F': 70, 'D': 68, 'G': 68},
    'ahl':   {'F': 62, 'D': 60, 'G': 62},
    'other': {'F': 58, 'D': 56, 'G': 58},   # ECHL, CHL, European, national (docs/leagues.md)
}


def group_of(pos):
    """F / D / G group of a position string ('C', 'LW/C', 'G', 'LD' ...)."""
    p = (pos or 'F').split('/')[0]
    return 'G' if p == 'G' else 'D' if p in ('D', 'LD', 'RD') else 'F'


def age_adj(age):
    """Signed-off age adjustment. No birth year: no adjustment (smallest sensible
    choice, recorded in the issue #19 report)."""
    if age is None:
        return 0
    if age <= 18: return -6
    if age <= 20: return -3
    if age <= 26: return 0
    if age <= 29: return -2
    return -4


def clamp_ovr(v):
    return max(40, min(99, int(v)))


def age_of(dob, era=ERA_YEAR):
    """Age of an ISO birth date ('YYYY-MM-DD', a bare year is fine). None when the
    source does not publish one (or it is not a year)."""
    if not dob or len(dob) < 4 or not dob[:4].isdigit():
        return None
    return era - int(dob[:4])


def base_overall(league, pos, age):
    """The policy overall with no override: league base + age adjustment, clamped.
    An unknown league key falls back to the 'other' (minor / European) table."""
    base = LEAGUE_BASE.get(league, LEAGUE_BASE['other'])
    return clamp_ovr(base[group_of(pos)] + age_adj(age))


def guess_role(g, ovr):
    """Depth role (2 = top ... 5 = bottom) from position group + overall - the same
    bands the GUI already uses for created players (gui/ops/sync_ops._guess_role)."""
    if g == 'G': return 2 if ovr >= 88 else 3 if ovr >= 80 else 4 if ovr >= 72 else 5
    if g == 'D': return 3 if ovr >= 78 else 4 if ovr >= 70 else 5
    return 2 if ovr >= 90 else 3 if ovr >= 80 else 4 if ovr >= 72 else 5


def guess_potential(age):
    """Signed-off potential rule: HIGH <= 22, MED <= 26, else LOW. No birth year -> LOW."""
    if age is None:
        return 'LOW'
    return 'HIGH' if age <= 22 else ('MED' if age <= 26 else 'LOW')


# ---------------------------------------------------------------- Part A guard

# The only tables the editor writes ratings into (model.summary: overall/attrs/role/
# potential/xf of a skater row, of a goalie row). A sync that touches anything else
# still does not violate Part A, so these two are exactly the guard's scope.
RATING_TABLES = ('dSvy', 'mHuy')


def snapshot_ratings(m):
    """Byte snapshot of every EXISTING player's rating rows (issue #21, Part A).

    Each table holds one rating row per player that existed at load; rows for players
    created later are appended *after* them, so a prefix this long covers exactly the
    ratings the sync must not touch. A save without the rating tables (the synthetic
    test fixture) snapshots nothing - the check then passes trivially.
    """
    d = m.d
    out = {}
    for tag in RATING_TABLES:
        T = d.tabs.get(tag)
        if T is None:
            continue
        cnt = T.rec_cnt
        out[tag] = (cnt, bytes(d.db[T.rec0: T.rec0 + cnt * T.rs]))
    return out


def check_ratings_unchanged(m, snap):
    """Raise ValueError if any pre-existing player's rating rows changed since `snap`.
    The apply path runs this once at the end of the sync; a violation means a policy
    bug (Part A), not something to paper over."""
    d = m.d
    for tag, (cnt, raw) in snap.items():
        T = d.tabs[tag]
        cur = bytes(d.db[T.rec0: T.rec0 + cnt * T.rs])
        if cur != raw:
            raise ValueError('ratings policy violation: the sync changed the ratings of '
                             'existing players (table %s). Existing players must keep their '
                             'ratings (issue #21) - report this as a bug.' % tag)


# ---------------------------------------------------------------- Part B lookups

def _name_keys(name):
    """Normalised lookup keys for a full name: as written, plus first/last swapped
    (the local files are written in either order)."""
    parts = name.split()
    keys = {norm(' '.join(parts))}
    if len(parts) >= 2:
        keys.add(norm(parts[-1] + ' ' + ' '.join(parts[:-1])))
    return keys


def load_overrides(path=None):
    """{name key: {'ovr': int, 'role': int|None, 'pot': str|None}} from the user's
    data/ratings_override.csv: one `Full Name|ovr[,role][,pot]` line per player,
    '#' comments and blank lines skipped. The user's own local data - denylisted by
    scripts/check_data_hygiene.py so it can never be committed or shipped."""
    path = path or os.path.join(HERE, '..', 'data', 'ratings_override.csv')
    out = {}
    try:
        lines = open(path, encoding='utf8').read().splitlines()
    except OSError:
        return out
    for line in lines:
        line = line.strip()
        if not line or line.startswith('#') or '|' not in line:
            continue
        name, rest = line.split('|', 1)
        f = rest.split(',')
        try:
            ovr = int(f[0].strip())
        except ValueError:
            continue
        role = int(f[1]) if len(f) > 1 and f[1].strip().isdigit() else None
        pot = f[2].strip().upper() if len(f) > 2 and f[2].strip().upper() in ('HIGH', 'MED', 'LOW') else None
        for k in _name_keys(name.strip()):
            out[k] = {'ovr': ovr, 'role': role, 'pot': pot}
    return out


def ea_table(paths=None):
    """{normalised name: (overall, position|None)} from the user's local EA tables:
    data/nhlratings.txt (`Name|ovr`) and data/ea300.txt (`id|First|Last|ovr|Pos`).
    Local-only (DATA_POLICY.md); a missing file is simply skipped."""
    if paths is None:
        paths = [os.path.join(HERE, '..', 'data', 'nhlratings.txt'),
                 os.path.join(HERE, '..', 'data', 'ea300.txt')]
    tab = {}
    for p in paths:
        try:
            lines = open(p, encoding='utf8').read().splitlines()
        except OSError:
            continue
        for line in lines:
            line = line.strip()
            if not line or line.startswith('#') or '|' not in line:
                continue
            f = line.split('|')
            if len(f) > 4:                        # ea300.txt: id|First|Last|ovr|Pos
                try:
                    tab[norm(f[1] + ' ' + f[2])] = (int(f[3]), {'CEN': 'C'}.get(f[4], f[4]))
                except ValueError:
                    pass
            elif len(f) == 2:                     # nhlratings.txt: Name|ovr
                try:
                    tab[norm(f[0])] = (int(f[1]), None)
                except ValueError:
                    pass
    return tab


def _lookup(tab, name):
    for k in _name_keys(name):
        if k in tab:
            return tab[k]
    return None


def for_new_player(src, league, model=None, overrides=None, ea=None, era=ERA_YEAR):
    """Ratings for a player a sync is about to create (issue #21, Part B).

    `src` is a sources.base.SrcPlayer (only name / pos / dob / ratings are read).
    -> {'ovr': int, 'role': int, 'pot': str, 'from': 'override'|'source'|'ea'|'formula'}.

    Priority (signed off): the user's override CSV > ratings the source publishes >
    the user's local EA tables > the league/age formula. `model` is accepted for the
    issue #19 call signature; the policy itself is pure and needs no save access.
    `overrides` / `ea` are the dicts built by load_overrides() / ea_table() - the
    defaults read the standard local data files (both are absent on a clean
    checkout, in which case the tiers simply do not apply).

    The result deliberately carries no X-Factor data: created players get none (the
    creation path zeros the ability slots).
    """
    if overrides is None:
        overrides = load_overrides()
    if ea is None:
        ea = ea_table()
    age = age_of(src.dob, era)
    ovr = role = pot = None
    frm = None
    o = _lookup(overrides, src.name)                 # 1. the user's own CSV
    if o is not None and o.get('ovr') is not None:
        ovr, frm = o['ovr'], 'override'
        role, pot = o.get('role'), o.get('pot')
    if ovr is None and src.ratings and src.ratings.get('ovr') is not None:   # 2. the source
        ovr, frm = int(src.ratings['ovr']), 'source'
        role, pot = src.ratings.get('role'), src.ratings.get('pot')
    if ovr is None:                                  # 3. the user's local EA tables
        e = _lookup(ea, src.name)
        if e is not None:
            ovr, frm = e[0], 'ea'
    if ovr is None:                                  # 4. the signed-off formula
        ovr, frm = base_overall(league, src.pos, age), 'formula'
    ovr = clamp_ovr(ovr)
    if role is None:
        role = guess_role(group_of(src.pos), ovr)
    if pot is None:
        pot = guess_potential(age)
    return {'ovr': ovr, 'role': int(role), 'pot': str(pot).upper(), 'from': frm}
