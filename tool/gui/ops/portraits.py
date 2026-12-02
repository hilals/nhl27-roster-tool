"""Player portraits: user/portrait_override/<wBIz>.dds, read by the patched emulator (issue #3: moved from ops.py)."""
import os
import model
from .common import _label

# ---------------- player portraits (user/portrait_override/<wBIz>.dds, read by the patched emulator)
import base64, shutil, time

def _pid(m, i): return int(m.d.player_get(int(i), 'wBIz'))

def portrait_info(m, i):
    w = _pid(m, i); f = os.path.join(model.PORT_DIR, f'{w}.dds'); src = os.path.join(model.PORT_DIR, 'src', f'{w}.png')
    return {'pid': w, 'has': os.path.isfile(f) and os.path.getsize(f) > 128, 'preview': os.path.isfile(src), 'dir_ok': os.path.isdir(model.PORT_DIR), 'dir': model.PORT_DIR}

def portrait_png(m, i):
    p = os.path.join(model.PORT_DIR, 'src', f'{_pid(m, i)}.png')
    if not os.path.isfile(p): raise ValueError('no preview stored')
    return open(p, 'rb').read()

def _backup_portrait(w):
    f = os.path.join(model.PORT_DIR, f'{w}.dds')
    if os.path.isfile(f) and os.path.getsize(f) > 128:          # an empty placeholder is just overwritten
        os.makedirs(os.path.join(model.PORT_DIR, 'backup'), exist_ok=True)
        shutil.move(f, os.path.join(model.PORT_DIR, 'backup', f'{w}_{time.strftime("%Y%m%d_%H%M%S")}.dds'))

def _validate_portrait_dds(data):
    import struct
    if len(data) != 233392 or data[:4] != b'DDS ' or data[84:88] != b'DXT5' or struct.unpack('<II', data[12:20]) != (340, 512) or struct.unpack('<I', data[28:32])[0] != 10:
        raise ValueError('not a 512x340 DXT5 .dds with 10 mip levels')

def portrait_set(m, i, dds_b64, png_b64=None):
    data = base64.b64decode(dds_b64); w = _pid(m, i)
    _validate_portrait_dds(data)
    os.makedirs(model.PORT_DIR, exist_ok=True); _backup_portrait(w)
    open(os.path.join(model.PORT_DIR, f'{w}.dds'), 'wb').write(data)
    if png_b64:
        os.makedirs(os.path.join(model.PORT_DIR, 'src'), exist_ok=True); open(os.path.join(model.PORT_DIR, 'src', f'{w}.png'), 'wb').write(base64.b64decode(png_b64))
    # Ensure database flags allow the silhouette portrait hook to trigger
    p = int(i); d = m.d; changed = False
    if d.player_get(p, 'fwFd') == 0:
        clean_tags = [('ywRO', 1), ('dCnv', 1), ('WlYF', 0), ('mHoV', 0), ('TBmW', 1), ('pPaD', 60019), ('CbNl', 60019)]
        clean_tags += [(t, 0) for t in ('kKhd', 'zutv', 'CCKM', 'ROYS', 'ytAj', 'zQrx', 'SvcL', 'VpIM', 'FwSS', 'BXgY', 'DECd', 'IhDG', 'AQdN', 'tmHg', 'oUIh', 'qgwv', 'NDxv', 'Upwy')]
        for tag, val in clean_tags:
            if d.player_get(p, tag) != val:
                d.player_put(p, tag, val)
                changed = True
        X = d.tabs['xmja']; xf = {f[0]: f for f in X.fields}
        for xi in range(X.rec_cnt):
            if d.get(X, xf, xi, 'wBIz') == w:
                d.put(X, xf, xi, 'vwKT', 0); d.put(X, xf, xi, 'DUUx', 0)
    if changed:
        m.edited.add(p)
        m.sidx_touch(p)      # issue #34: the player's edited flag changed (only that field)
        return f'Portrait saved for {_label(m, p)} (id {w}). Note: player flags updated; save the roster and restart the game.'
    return f'Portrait saved for {_label(m, int(i))} (id {w}). Restart the game to see it.'

def portrait_remove(m, i):
    w = _pid(m, i)
    f = os.path.join(model.PORT_DIR, f'{w}.dds')
    if not os.path.isfile(f) or os.path.getsize(f) <= 128: raise ValueError('he has no custom portrait')
    _backup_portrait(w)
    open(f, 'wb').close()          # keep an empty placeholder so the emulator still tracks him (otherwise he would show another player's picture)
    return f'Portrait removed for {_label(m, int(i))}. Restart the game.'


# ---------------- portrait library (Tools tab, issue #27)

def _lib_team(m, i):
    """Short club label for the library: NHL tri, else the farm / Euro club name, else Free agent."""
    t = m.team_tri(i)
    if t: return t
    d = m.d; t_ = d.player_get(i, 'dXSB')
    if t_:
        c = m.club_name(t_) or (m.club_name(d.player_get(i, 'dbBW')) if d.player_get(i, 'dbBW') else '')
        if c: return c
    return 'Free agent'

def portrait_library(m):
    """Read-only inventory of user/portrait_override for the library manager (issue #27).

    Files are keyed by game id (wBIz); `player.id` is the row index in the open save
    (the same index /api/portrait/<id> uses). `missing` lists created players
    (wBIz >= 56000, the same rule as model.ensure_portrait_placeholders) without a file;
    the game shows those as grey silhouettes.
    """
    d = m.d
    have = {}
    if model.PORT_DIR and os.path.isdir(model.PORT_DIR):
        for n in os.listdir(model.PORT_DIR):
            if n.endswith('.dds'):
                w = n[:-4]
                if w.isdigit():
                    size = os.path.getsize(os.path.join(model.PORT_DIR, n))
                    have[int(w)] = {'id': int(w), 'size': size, 'real': size > 128,
                                    'preview': os.path.isfile(os.path.join(model.PORT_DIR, 'src', n[:-4] + '.png'))}
    by_w = {}
    for i in range(d.P.n):
        by_w.setdefault(int(d.player_get(i, 'wBIz')), i)
    files = []
    for w in sorted(have):
        e = dict(have[w])
        i = by_w.get(w)
        e['player'] = {'id': i, 'name': _label(m, i), 'team': _lib_team(m, i)} if i is not None else None
        files.append(e)
    missing = []
    for i in range(d.P.n):
        w = int(d.player_get(i, 'wBIz'))
        if w >= 56000 and w not in have:
            missing.append({'id': i, 'name': _label(m, i), 'pos': model.POS.get(d.player_get(i, 'gkKW'), '?'), 'team': _lib_team(m, i)})
    return {'dir_ok': bool(model.PORT_DIR and os.path.isdir(model.PORT_DIR)), 'dir': model.PORT_DIR, 'files': files, 'missing': missing}

def _lib_resolve(m, who, orphan=False):
    """`who` -> (row index, game id). A player's row index by default; a raw game id when orphan=True."""
    if orphan:
        return None, int(who)
    i = int(who)
    if not (0 <= i < m.d.P.n): raise ValueError('no such player (id %d) in the open roster' % i)
    return i, _pid(m, i)

def portrait_set_file(m, id_, dds_b64, png_b64=None):
    """Write a portrait file for a raw game id (an orphan file, issue #27). Same DXT5 check as portrait_set."""
    data = base64.b64decode(dds_b64)
    _validate_portrait_dds(data)
    os.makedirs(model.PORT_DIR, exist_ok=True); _backup_portrait(id_)
    open(os.path.join(model.PORT_DIR, f'{id_}.dds'), 'wb').write(data)
    if png_b64:
        os.makedirs(os.path.join(model.PORT_DIR, 'src'), exist_ok=True)
        open(os.path.join(model.PORT_DIR, 'src', f'{id_}.png'), 'wb').write(base64.b64decode(png_b64))
    return f'Portrait file saved for id {id_}. Restart the game to see it.'

def portrait_file_remove(m, id_):
    """Delete the portrait file of a raw game id (real files go to backup/ first, issue #27)."""
    f = os.path.join(model.PORT_DIR, f'{id_}.dds')
    if not os.path.isfile(f): raise ValueError('no portrait file for id %d' % id_)
    _backup_portrait(id_)
    if os.path.isfile(f): os.remove(f)   # a real file was just moved to backup/; an empty placeholder is deleted
    s = os.path.join(model.PORT_DIR, 'src', f'{id_}.png')
    if os.path.isfile(s):
        os.makedirs(os.path.join(model.PORT_DIR, 'backup'), exist_ok=True)
        shutil.move(s, os.path.join(model.PORT_DIR, 'backup', f'{id_}_{time.strftime("%Y%m%d_%H%M%S")}.png'))
    return f'Portrait file for id {id_} removed. Restart the game.'

def portrait_lib_remove(m, i, orphan=False):
    """Remove of the library (issue #27): a player keeps an empty placeholder (like the
    editor's Remove, so the emulator still tracks him); an orphan id's file is deleted."""
    if not orphan:
        return portrait_remove(m, i)
    return portrait_file_remove(m, int(i))

def portrait_relink(m, who, to, orphan=False):
    """Move the portrait file of a player (row index) or an orphan game id onto player `to`
    (row index). Any portrait `to` already has goes to backup/ first; a known-player source
    keeps an empty placeholder behind it so the emulator still tracks him (issue #27)."""
    si, w = _lib_resolve(m, who, orphan)
    ti, nw = _lib_resolve(m, to, False)
    if nw == w: raise ValueError('choose a different player')
    src = os.path.join(model.PORT_DIR, f'{w}.dds')
    if not os.path.isfile(src): raise ValueError('no portrait file to move for this player')
    if os.path.getsize(src) <= 128: raise ValueError('this player has no portrait to move (only a placeholder)')
    data = open(src, 'rb').read()
    p = os.path.join(model.PORT_DIR, 'src', f'{w}.png')
    pdata = open(p, 'rb').read() if os.path.isfile(p) else None
    _backup_portrait(w); _backup_portrait(nw)
    if os.path.isfile(src): os.remove(src)      # a real file is gone once backed up
    tp = os.path.join(model.PORT_DIR, 'src', f'{nw}.png')
    if os.path.isfile(tp):
        os.makedirs(os.path.join(model.PORT_DIR, 'backup'), exist_ok=True)
        shutil.move(tp, os.path.join(model.PORT_DIR, 'backup', f'{nw}_{time.strftime("%Y%m%d_%H%M%S")}.png'))
    os.makedirs(model.PORT_DIR, exist_ok=True)
    open(os.path.join(model.PORT_DIR, f'{nw}.dds'), 'wb').write(data)
    if pdata is not None:
        os.makedirs(os.path.join(model.PORT_DIR, 'src'), exist_ok=True)
        open(os.path.join(model.PORT_DIR, 'src', f'{nw}.png'), 'wb').write(pdata)
        if os.path.isfile(p): os.remove(p)
    if not orphan:
        open(src, 'wb').close()      # empty placeholder so the original player is still tracked
    return f'Portrait of id {w} moved to {_label(m, ti)} (id {nw}). Restart the game.'

def portrait_placeholder(m, i):
    """Create the empty placeholder file of a player created in the editor (issue #27): the
    game then tracks him (grey silhouette) instead of showing another player's picture."""
    w = _pid(m, i)
    os.makedirs(model.PORT_DIR, exist_ok=True)
    f = os.path.join(model.PORT_DIR, f'{w}.dds')
    if os.path.isfile(f):
        return f'{_label(m, int(i))} already has a file (id {w}).'
    open(f, 'wb').close()
    return f'Created the placeholder file for {_label(m, int(i))} (id {w}); the game will show the silhouette until a picture is saved. Restart the game.'

def portrait_match(m, names):
    """Match file names (or "Last, First" / "First Last" strings) against players of the open
    save for bulk import (issue #27): case / punctuation / number insensitive. Returns
    {name: player or None}."""
    import re
    def norm(s):
        s = re.sub(r'\d+', '', s.lower())
        s = re.sub(r'[^a-z]+', ' ', s)
        return re.sub(r'\s+', ' ', s).strip()
    cands = {}
    for i in range(m.d.P.n):
        first, last = m.names[i]
        for key in (norm(last + ' ' + first), norm(first + ' ' + last)):
            cands.setdefault(key, i)
    out = {}
    for name in names:
        stem = os.path.splitext(os.path.basename(str(name)))[0]
        i = cands.get(norm(stem))
        out[name] = {'id': i, 'name': _label(m, i), 'team': _lib_team(m, i)} if i is not None else None
    return out
