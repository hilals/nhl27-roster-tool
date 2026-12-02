"""One-click update for the packaged Windows build.

What it does, in order:
  1. prepare(): download the release zip and its .sha256 from this repo's GitHub release,
     check the checksum, check the zip is the shape of this tool, unpack it to <root>\\update\\new;
  2. apply():   write a small helper script and start it; the editor then exits. The helper waits for
     the editor to close, copies the current program files to <root>\\update\\previous, copies the new
     ones over the old (never config.json or slot_names.json, never deleting anything), and starts the
     editor again. If the copy fails it puts the previous files back.

Only the packaged build can do this (the editor's own python.exe lives in <root>\\python and could not
be replaced while running otherwise). From a git checkout the update notice just links to the release.
The release to install is always looked up here, from this repo's releases page - never taken from the
request that asked for the update. Nothing in this module touches roster saves.
"""
import hashlib, os, re, shutil, subprocess, sys, urllib.request, zipfile

import update_check

DOWNLOAD_PREFIX = 'https://github.com/%s/releases/download/' % update_check.REPO
MAX_ZIP = 300 * 1024 * 1024          # the real zip is about 25 MB
MAX_UNPACKED = 1024 * 1024 * 1024
ZIP_NAME = re.compile(r'^nhl24-roster-editor-v[0-9][0-9A-Za-z.\-]*\.zip$')
KEEP = ('config.json', 'slot_names.json')           # the person's own files: never overwritten
MUST_HAVE = ('tool/gui/version.py', 'tool/gui/server.py', 'run_gui.bat', 'python/python.exe')
_state = {'busy': False}


class UpdateError(ValueError):
    pass


def _root():
    import model
    return model.ROOT


def supported(root=None):
    """True only in the packaged Windows build: the bundled interpreter is what is running."""
    root = os.path.abspath(root or _root())
    py = os.path.join(root, 'python', 'python.exe')
    try:
        if '%' in root: return False          # a percent sign would be read as a variable by the batch helper
        return os.name == 'nt' and os.path.isfile(py) and os.path.normcase(os.path.abspath(sys.executable)) == os.path.normcase(py)
    except Exception:
        return False


def pick_assets(assets):
    """(zip, checksum) assets of a release, or None when it has no zip + .sha256 pair from this repo."""
    by = {a.get('name'): a for a in assets or [] if a.get('name')}
    for name, a in sorted(by.items()):
        s = by.get(name + '.sha256')
        if ZIP_NAME.match(name) and s and str(a.get('url', '')).startswith(DOWNLOAD_PREFIX) and str(s.get('url', '')).startswith(DOWNLOAD_PREFIX):
            return a, s
    return None


def can_update(info, root=None):
    """Whether the Update now button makes sense for a release info dict from update_check.check()."""
    return bool(info.get('update')) and supported(root) and pick_assets(info.get('assets')) is not None


def parse_checksum(text, zip_name):
    """'<64 hex>  <name>' (sha256sum / Get-FileHash style); returns the lower-case hex or raises."""
    for line in str(text).splitlines():
        parts = line.strip().split()
        if parts and re.fullmatch(r'[0-9a-fA-F]{64}', parts[0]):
            if len(parts) > 1 and parts[1].lstrip('*') != zip_name:
                raise UpdateError('the checksum file is for a different file (%s)' % parts[1])
            return parts[0].lower()
    raise UpdateError('the checksum file is empty or unreadable')


def _download(url, dest, limit, opener=None):
    """Stream url to dest, refusing anything over limit bytes; returns the sha256 of what was written."""
    h = hashlib.sha256(); n = 0
    req = urllib.request.Request(url, headers={'User-Agent': 'nhl-24-roster-editor-updater'})
    with (opener or urllib.request.urlopen)(req, timeout=30) as r, open(dest, 'wb') as f:
        while True:
            b = r.read(1 << 16)
            if not b: break
            n += len(b)
            if n > limit: raise UpdateError('the download is larger than expected; stopped')
            h.update(b); f.write(b)
    return h.hexdigest()


def _norm(member):
    return member.replace('\\', '/').lstrip('/')


def safe_unpack(zip_path, dest):
    """Unpack the release zip into dest after checking every entry; returns the unpacked tool folder.
    Refuses paths that climb out of dest, drive letters, absurd sizes and zips that are not this tool."""
    with zipfile.ZipFile(zip_path) as z:
        infos = z.infolist()
        if sum(i.file_size for i in infos) > MAX_UNPACKED: raise UpdateError('the zip unpacks to more than expected; stopped')
        tops = set()
        for i in infos:
            n = _norm(i.filename)
            parts = [p for p in n.split('/') if p]
            if not parts: continue
            if '..' in parts or re.match(r'^[A-Za-z]:', n) or n.startswith('//'): raise UpdateError('the zip has an unsafe path: ' + i.filename)
            tops.add(parts[0])
        if len(tops) != 1: raise UpdateError('the zip does not hold one program folder')
        top = tops.pop()
        names = {_norm(i.filename) for i in infos}
        for need in MUST_HAVE:
            if top + '/' + need not in names: raise UpdateError('this zip is not the roster editor (missing %s)' % need)
        os.makedirs(dest, exist_ok=True)
        base = os.path.abspath(dest)
        for i in infos:
            target = os.path.abspath(os.path.join(base, *[p for p in _norm(i.filename).split('/') if p]))
            if target != base and not target.startswith(base + os.sep): raise UpdateError('the zip has an unsafe path: ' + i.filename)
        z.extractall(base)
    return os.path.join(base, top)


def read_version(tool_root):
    s = open(os.path.join(tool_root, 'tool', 'gui', 'version.py'), encoding='utf8').read()
    m = re.search(r"__version__\s*=\s*['\"]([^'\"]+)['\"]", s)
    if not m: raise UpdateError('the new version has no version number')
    return m.group(1)


def prepare(info, root=None, opener=None):
    """Download, verify and unpack the release described by info (update_check.check()). Returns {'version', 'new_root'}."""
    root = os.path.abspath(root or _root())
    if not info.get('update'): raise UpdateError('you already have the newest version')
    if not supported(root): raise UpdateError('this copy cannot update itself; download the new zip from the releases page')
    pair = pick_assets(info.get('assets'))
    if not pair: raise UpdateError('this release has no checksummed download; get it from the releases page')
    if _state['busy']: raise UpdateError('an update is already being prepared')
    _state['busy'] = True
    try:
        work = os.path.join(root, 'update')
        os.makedirs(work, exist_ok=True)
        for n in os.listdir(work):                 # clear leftovers of an earlier attempt, but keep the backup of the last update
            if n != 'previous':
                p = os.path.join(work, n)
                shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else os.remove(p)
        zip_asset, sum_asset = pair
        zpath = os.path.join(work, zip_asset['name'])
        got = _download(zip_asset['url'], zpath, MAX_ZIP, opener)
        spath = os.path.join(work, sum_asset['name'])
        _download(sum_asset['url'], spath, 4096, opener)
        want = parse_checksum(open(spath, encoding='utf8', errors='replace').read(), zip_asset['name'])
        if got != want:
            os.remove(zpath)
            raise UpdateError('the download does not match its checksum, so it was thrown away')
        new_root = safe_unpack(zpath, os.path.join(work, 'new'))
        ver = read_version(new_root)
        tag = str(info.get('latest', '')).lstrip('vV')
        if tag and ver != tag: raise UpdateError('the zip is version %s but the release is %s' % (ver, tag))
        os.remove(zpath)
        return {'version': ver, 'new_root': new_root}
    except OSError as e:
        raise UpdateError('could not prepare the update: %s' % e)
    finally:
        _state['busy'] = False


def helper_script(root, new_root, pid):
    """The Windows batch file that swaps the files once the editor has exited."""
    root, new_root = os.path.abspath(root), os.path.abspath(new_root)
    keep = ' '.join(KEEP)
    return '\r\n'.join([
        '@echo off',
        'setlocal',
        'set "SYS=%SystemRoot%\\System32"',          # Windows' own tools, not look-alikes earlier on the PATH
        'set "ROOT=%s"' % root,
        'set "NEW=%s"' % new_root,
        'set "BAK=%ROOT%\\update\\previous"',
        'set "LOG=%ROOT%\\update\\update.log"',
        'echo Waiting for the editor to close... > "%LOG%"',
        # Wait-Process returns when the editor has exited (or at once if it already has); no pipes, so it also works without a visible console
        '"%SYS%\\WindowsPowerShell\\v1.0\\powershell.exe" -NoProfile -NonInteractive -Command "try { Wait-Process -Id ' + str(int(pid)) + ' -Timeout 120 -ErrorAction Stop } catch { }" >nul 2>nul',
        'echo Backing up the current version... >> "%LOG%"',
        'if exist "%BAK%" rmdir /s /q "%BAK%"',
        '"%SYS%\\robocopy.exe" "%ROOT%" "%BAK%" /E /XD "%ROOT%\\update" /R:3 /W:1 /NFL /NDL /NJH /NJS /NP >> "%LOG%"',
        'if errorlevel 8 goto nocopy',
        'echo Copying the new version... >> "%LOG%"',
        '"%SYS%\\robocopy.exe" "%NEW%" "%ROOT%" /E /XF ' + keep + ' /R:5 /W:1 /NFL /NDL /NJH /NJS /NP >> "%LOG%"',
        'if errorlevel 8 goto restore',
        'echo Updated. >> "%LOG%"',
        'rmdir /s /q "%ROOT%\\update\\new"',
        'goto start',
        ':restore',
        'echo The copy failed; putting the previous version back... >> "%LOG%"',
        '"%SYS%\\robocopy.exe" "%BAK%" "%ROOT%" /E /XD "%ROOT%\\update" /R:5 /W:1 /NFL /NDL /NJH /NJS /NP >> "%LOG%"',
        'goto start',
        ':nocopy',
        'echo The backup failed, so nothing was changed. >> "%LOG%"',
        ':start',
        'start "NHL 24 Roster Editor" /D "%ROOT%" "%ROOT%\\python\\python.exe" "%ROOT%\\tool\\gui\\server.py" --no-browser',
        'endlocal',
        '',
    ])


def apply(new_root, root=None, pid=None, popen=None):
    """Write the helper next to the unpacked update and start it detached. The caller then exits the editor."""
    root = os.path.abspath(root or _root())
    if not os.path.isfile(os.path.join(new_root, 'tool', 'gui', 'version.py')): raise UpdateError('there is no prepared update; press Update now again')
    script = os.path.join(root, 'update', 'apply_update.cmd')
    open(script, 'w', encoding='ascii', newline='').write(helper_script(root, new_root, pid or os.getpid()))
    flags = 0x00000200 | 0x08000000      # CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW: its own hidden console, so it outlives the editor
    (popen or subprocess.Popen)(['cmd.exe', '/c', script], cwd=os.path.join(root, 'update'), creationflags=flags,
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    return script
