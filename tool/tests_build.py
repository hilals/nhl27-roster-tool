import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nhlsave, nhlapi, sync, lines, newplayers
from rostermod import DB
S = r'D:\Games\NHL 24\user\home\1000\savedata\CUSA37933\\' if os.name == 'nt' else os.environ['HOME'] + '/mnt/NHL 24/user/home/1000/savedata/CUSA37933/'
HERE = os.path.dirname(os.path.abspath(__file__))

def build(out, tweak=None, create_names_only=False, do_ratings=False, do_create=False, crc_seg=None, update_table_crcs=True, update_crc_value=True):
    api = nhlapi.load_cache(os.path.join(HERE, '..', 'data', 'api32.txt'))
    r = nhlsave.Roster(S + 'RosterCustom3'); d = DB(r.db); sy = sync.Sync(d)
    plan = sy.plan(api); sy.apply(plan, True)
    import ea300
    ea_full = ea300.load(); ea300.setup_rank(ea_full, api); ea = ea300.ovr_map(ea_full)
    import newplayers as _np; _np.EA_FULL.update(ea_full)
    if create_names_only:
        def recycle(sy_, sk, victim, tmpl, rec):
            d_ = sy_.d
            d_.set_names(victim, rec[1], rec[2])
            if 1 <= rec[3] <= 98:
                d_.player_put(victim, 'sVRt', rec[3])
                for r_ in d_.roster_row(victim, d_.player_get(victim, 'dXSB') - 1): sy_.ep(r_, 'sVRt', rec[3])
        newplayers.recycle = recycle
        newplayers.create_players(sy, plan, api, ea)
    if do_ratings:
        import ratings; ratings.update_ratings(sy, plan, ea)
    if do_create == 'v2':
        newplayers.create_players_v2(sy, plan, api, ea)
    elif do_create:
        newplayers.create_players(sy, plan, api, ea)
    sy.created = set(plan.get('created', ()))
    lines.autolines(sy, plan, teams=sorted({sync.TRI_TEAM0[t] for t in api}))
    if tweak: tweak(d, sy)
    if crc_seg:
        for c in r.chunks:
            if b'CRCValue' in c[1]:
                txt = c[1].decode()
                import re
                cur = re.search(r'CRCValue":"(\w+)"', txt).group(1)
                segs = [cur[i:i+6] for i in range(0, 54, 6)]
                for k, v in crc_seg.items(): segs[k] = v
                c[1] = txt.replace(cur, ''.join(segs)).encode()
    r.save(S + out, title=None, update_table_crcs=update_table_crcs, update_crc_value=update_crc_value)
    print('saved', out)

def sk_row(d, last, first):
    sk = newplayers.Skaters(type('X', (), {'d': d})())
    p = d.find(last, first)[0]
    return sk, sk.row(p)

def big(d, sy):
    sk, row = sk_row(d, 'McDavid', 'Connor')
    for c in newplayers.RATING_COLS:
        v = d.get(sk.T, sk.f, row, c)
        d.put(sk.T, sk.f, row, c, min(127, v + 20))
def one(d, sy):
    sk, row = sk_row(d, 'Suzuki', 'Nick')
    c = newplayers.RATING_COLS[0]
    d.put(sk.T, sk.f, row, c, d.get(sk.T, sk.f, row, c) - 3)

def mat(d, sy):
    sk, row = sk_row(d, 'Matthews', 'Auston')
    c = newplayers.RATING_COLS[0]
    d.put(sk.T, sk.f, row, c, d.get(sk.T, sk.f, row, c) - 3)

if __name__ == '__main__':
    which = sys.argv[1]
    if which == 'big': build('RosterCustom5', big)
    if which == 'names': build('RosterCustom6', None, True)
    if which == 'one': build('RosterCustom6', one)
    if which == 'ratings': build('RosterCustom4', None, False, True, False)
    if which == 'create': build('RosterCustom5', None, False, False, True)
    if which == 'ctl_lines': build('RosterCustom4')
    if which == 'ctl_big': build('RosterCustom5', big)
    if which == 'ctl_mat': build('RosterCustom6', mat)
    if which == 'real':
        import roles; build('RosterCustom4', lambda d, sy: (roles.apply(d, sy), roles.force_roles(d, sy), roles.potential(d, sy), __import__('manual').apply(d, sy)), False, True, 'v2')
    if which == 'all_fixed':
        # Test 1 (RosterCustom4): Trades + Lines + McDavid +20 ratings with ONLY TDB trailing table CRCs updated
        build('RosterCustom4', big, update_table_crcs=True, update_crc_value=False)
        # Test 2 (RosterCustom5): Trades + Lines + Ratings refresh + Renamed players (ubPc + eGlu + dSvy) with TDB CRCs + CRCValue updated
        build('RosterCustom5', None, create_names_only=True, do_ratings=True, do_create=False, update_table_crcs=True, update_crc_value=True)
        # Test 3 (RosterCustom6): Full build: Trades + Lines + Ratings refresh + Newly created players (recycled ubPc + dSvy)
        build('RosterCustom6', None, create_names_only=False, do_ratings=True, do_create=True, update_table_crcs=True, update_crc_value=True)
    ORIG = ['0QVwyf','34Qbld','05Kref','2SeQBu','2iRz0X','2Yk9qA','26t3IO','4Kxbim','4gfDL8']
    if which == 'v1': build('RosterCustom4', big, crc_seg={5: ORIG[5]})
    if which == 'v2': build('RosterCustom5', big, crc_seg={5: '3abcDE'})
    if which == 'v3': build('RosterCustom6', big, crc_seg={i: v for i, v in enumerate(ORIG)})
    if which in ('p_fast','p_hc3','p_raw'):
        nhlsave.PACK = which[2:]
        build({'p_fast':'RosterCustom4','p_hc3':'RosterCustom5','p_raw':'RosterCustom6'}[which], big)

