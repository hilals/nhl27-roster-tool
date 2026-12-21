"""Diagnostics bundle (issue #31, plan item 31).

Pure module: builds a small zip of plain-text files that help support figure out
what is going wrong on a machine without asking the user to dig through folders:
versions, the path configuration (the user name is redacted), the last 200 server
log lines and self-test results. The bundle must never contain save data - no
player names, no ratings, no roster rows (the self test only reports counts and
pass/fail facts). The server's GET /api/diagnostics route serves the zip.
"""
import getpass, importlib, io, os, platform, re, sys, time, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
if os.path.dirname(HERE) not in sys.path:
    sys.path.insert(0, os.path.dirname(HERE))
import model, version            # noqa: E402  (model puts tool/ on the path for nhlsave & verify_crc)
import nhlsave, verify_crc       # noqa: E402

def redact(s):
    """Replace anything that identifies the user with <user>: the profile directory,
    any Users\\<name> path segment (case-insensitive - Windows paths are) and the
    Windows AppData directory (which sits inside the profile on modern Windows)."""
    if not s:
        return s
    out = str(s)
    home = os.path.expanduser('~')
    if home:
        out = out.replace(home, '<user>')
    user = getpass.getuser()
    if user:
        out = re.sub(r'(?i)users[\\/]' + re.escape(user) + r'\b', 'Users/<user>', out)
    appdata = os.environ.get('APPDATA', '')
    if appdata:
        out = out.replace(appdata, '<user>\\AppData\\Roaming')
    return out

def _lib(name):
    try:
        m = importlib.import_module(name)
        return 'ok (' + str(getattr(m, '__version__', 'no version reported')) + ')'
    except Exception as e:
        return 'MISSING (%s: %s)' % (type(e).__name__, e)

# A packaged build can write "<version>+<commit>" here (the Linux AppImage build of the sister tool does); source
# checkouts and today's Windows build have no such file, so the bundle says "(not recorded)".
BUILD_ID_PATH = os.path.join(os.path.dirname(os.path.dirname(HERE)), 'BUILD_ID')

def _build_id():
    """Which build this is, so a bundle can say whether it came from the build that has a given fix. Only a short
    version+commit token is accepted: anything else in the file is treated as not recorded."""
    try:
        s = open(BUILD_ID_PATH, encoding='utf8').read().strip()
    except OSError:
        return '(not recorded)'
    return s if re.fullmatch(r'[0-9A-Za-z.+_-]{1,80}', s) else '(not recorded)'

def _versions_text():
    txt = '\n'.join([
        'NHL 27 Roster Editor - diagnostics',
        'Created: ' + time.strftime('%Y-%m-%d %H:%M:%S'),
        '',
        'Tool version:  ' + version.__version__,
        'Build:         ' + _build_id(),
        'Python:        ' + platform.python_version() + '  (' + sys.executable + ')',
        'Platform:      ' + platform.platform(),
        'lz4:           ' + _lib('lz4'),
        'xxhash:        ' + _lib('xxhash'),
    ])
    return redact(txt)    # sys.executable may sit inside the user profile

def _config_text():
    p = model.PATH_INFO
    lines = [
        'Path configuration (user name redacted as <user>)',
        'ok:        ' + str(p.get('ok')),
        'source:    ' + str(p.get('source')),
        'saves:     ' + redact(p.get('saves') or '(none)'),
        'game:      ' + redact(p.get('game') or '(none)'),
        'backups:   ' + redact(p.get('backups') or '(none)'),
        'portraits: ' + redact(p.get('portraits') or '(none)'),
        'slots:     %s found, %s writable' % (p.get('slots', 0), ', '.join(p.get('writable', [])) or 'none'),
    ]
    if p.get('looked'):
        lines.append('looked at:')
        lines += ['  ' + redact(x) for x in p['looked']]
    try:
        cfg = open(model.CONFIG, encoding='utf8').read()
    except OSError:
        cfg = None
    if cfg is not None:
        lines += ['', 'config.json:', redact(cfg).rstrip()]
    return '\n'.join(lines)

def _slot_files_text(src):
    """How the open slot's NAME file and INDEX look, as printable text: the slot name (and anything stuck to it)
    and the first 32 bytes of INDEX. Slot names only, no save content. Added because a Save failed on one
    platform's slot with 'slot names must keep the same length' and the bundle could not show why."""
    def show(b): return repr(bytes(b))[1:]
    try:
        name = open(os.path.join(src, 'NAME'), 'rb').read()
        idx = open(os.path.join(src, 'INDEX'), 'rb').read()
        return ['NAME file:     %d bytes %s' % (len(name), show(name[:48])),
                'INDEX:         %d bytes, starts %s' % (len(idx), show(idx[:32]))]
    except OSError as e:
        return ['NAME / INDEX:  could not be read (%s)' % type(e).__name__]

def _selftest_text(m):
    lines = [
        'lz4 import:    ' + _lib('lz4'),
        'xxhash import: ' + _lib('xxhash'),
        'tkinter:       ' + _lib('tkinter') + '  (needed only for the Browse button)',
    ]
    p = model.PATH_INFO
    if p.get('ok'):
        lines.append('Game folder:   ok - ' + redact(p.get('saves')) + ' (%s, %d slots)' % (p.get('source'), p.get('slots', 0)))
    else:
        lines.append('Game folder:   NOT FOUND - the editor is showing the setup screen; the folders it looked at are listed in config.txt')
    if m is None:
        lines.append('Roster loaded: none (the checks below need a loaded roster, so they were skipped)')
        return '\n'.join(lines)
    lines += [
        'Roster loaded: %s (%s)' % (m.slot, model.slot_label(m.slot)),
        'Players:       %d in the save' % m.d.P.n,
        'Unsaved edits: %d' % len(m.edited),
    ]
    src = os.path.join(model.SAVES, m.slot)
    if not os.path.isfile(os.path.join(src, 'DATA')):
        lines.append('CRC check:     could not run - slot folder %s is not on disk anymore' % redact(src))
        return '\n'.join(lines)
    lines += _slot_files_text(src)
    try:
        bad = verify_crc.check(bytes(nhlsave.Roster(src).db))
        if not verify_crc.check_index(src):
            bad.append('INDEX')
        lines.append('CRC check:     ' + ('ok - the saved slot on disk reads back correctly' if not bad else 'FAILED - ' + ', '.join(bad)))
    except Exception as e:
        lines.append('CRC check:     FAILED - the slot could not be read (%s: %s)' % (type(e).__name__, e))
    return '\n'.join(lines)

def collect(m=None, log=()):
    """Ordered (filename, text) entries for the bundle. log = recent server log lines
    (the server passes its ring buffer); m = the loaded model or None."""
    entries = [
        ('versions.txt', _versions_text()),
        ('config.txt', _config_text()),
        ('server_log.txt', '\n'.join(log) if log else '(no requests logged since the server started)'),
        ('selftest.txt', _selftest_text(m)),
    ]
    manifest = ['Diagnostics bundle - created ' + time.strftime('%Y-%m-%d %H:%M:%S'),
                'Tool version: ' + version.__version__,
                'Build: ' + _build_id(),
                'This bundle contains no save data: no player names, ratings or roster rows.', '',
                'Files:']
    manifest += ['%s  (%d bytes)' % (fn, len(text)) for fn, text in entries]
    entries.append(('MANIFEST.txt', '\n'.join(manifest)))
    return entries

def build_zip(entries):
    """(filename, zip bytes) - same shape as ops.export_package."""
    name = 'NHL27-Diagnostics-' + time.strftime('%Y-%m-%d-%H%M')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for fn, text in entries:
            z.writestr(name + '/' + fn, text)
    return name + '.zip', buf.getvalue()
