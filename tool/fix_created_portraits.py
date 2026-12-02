"""Ensure all created players and players with custom portrait overrides display silhouette / custom photos.

Players without official EA headshots (fwFd == 0) require:
  ywRO = 1, dCnv = 1, WlYF = 0, mHoV = 0, TBmW = 1
for the game engine to render the grey silhouette portrait (hash 0xc0b20d9c0948575a),
which triggers the emulator's texture_cache portrait override hook.

Usage: python fix_created_portraits.py <slot> [--dry]
"""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 'gui'))
import model

def fix_slot(slot, dry=False):
    # Check override IDs on disk
    port_dir = os.path.join(HERE, '..', '..', 'user', 'portrait_override')
    override_ids = set()
    if os.path.isdir(port_dir):
        for fname in os.listdir(port_dir):
            if fname.endswith('.dds'):
                base = fname[:-4]
                if base.isdigit():
                    override_ids.add(int(base))

    m = model.Model(slot)
    d = m.d
    P = d.P

    clean_tags = [('ywRO', 1), ('dCnv', 1), ('WlYF', 0), ('mHoV', 0), ('TBmW', 1), ('pPaD', 60019), ('CbNl', 60019)]
    clean_tags += [(t, 0) for t in ('kKhd', 'zutv', 'CCKM', 'ROYS', 'ytAj', 'zQrx', 'SvcL', 'VpIM', 'FwSS', 'BXgY', 'DECd', 'IhDG', 'AQdN', 'tmHg', 'oUIh', 'qgwv', 'NDxv', 'Upwy')]
    X = d.tabs.get('xmja')
    xf = {f[0]: f for f in X.fields} if X else {}

    fixed = 0
    for i in range(P.rec_cnt):
        w = d.player_get(i, 'wBIz')
        team = d.player_get(i, 'dXSB')
        # Check if player has custom portrait or is created player in NHL/AHL
        is_target = (w in override_ids) or (w >= 56000 and 1 <= team <= 68)
        if is_target and d.player_get(i, 'fwFd') == 0:
            needs_fix = False
            for tag, want in clean_tags:
                if d.player_get(i, tag) != want:
                    needs_fix = True
                    if not dry:
                        d.player_put(i, tag, want)
            if X and not dry:
                for xi in range(X.rec_cnt):
                    if d.get(X, xf, xi, 'wBIz') == w:
                        d.put(X, xf, xi, 'vwKT', 0)
                        d.put(X, xf, xi, 'DUUx', 0)
            if needs_fix:
                fixed += 1
                if not dry:
                    m.edited.add(i)

    print(f"{slot}: {fixed} players {'would be fixed' if dry else 'fixed'}.")
    if not dry and fixed > 0:
        res = m.save(slot)
        print("Save result:", res)

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python fix_created_portraits.py <slot> [--dry]")
        sys.exit(1)
    slot = sys.argv[1]
    dry = '--dry' in sys.argv
    fix_slot(slot, dry)
