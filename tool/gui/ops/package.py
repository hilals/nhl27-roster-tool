"""Share the saved slot of an edited roster as an installable zip (issue #3: moved from ops.py)."""
import os, io
import model

_INSTALL_PS1 = r'''param([string]$Game)
$enc = [Text.Encoding]::GetEncoding(28591)
Write-Host "NHL 24 PC - Roster install (__TITLE__)"
Write-Host "Close the game first."
if (-not $Game) { $Game = Read-Host 'Game folder (the one that contains "user"), e.g. D:\Games\NHL 24' }
$Game = $Game.Trim('"')
$sd = Join-Path $Game 'user\home\1000\savedata\CUSA37933'
if (-not (Test-Path $sd)) { Write-Host "Could not find $sd"; exit 1 }
Write-Host ""
for ($i = 0; $i -le 9; $i++) {
  $p = Join-Path $sd "RosterCustom$i"
  $state = if (Test-Path $p) { 'IN USE (will be backed up and replaced)' } else { 'empty' }
  Write-Host ("  Custom Roster {0} (slot {1}): {2}" -f ($i + 1), $i, $state)
}
$n = Read-Host "`nInstall into which Custom Roster number (1-10)?"
if ($n -notmatch '^(10|[1-9])$') { Write-Host 'Enter a number from 1 to 10.'; exit 1 }
$slot = [int]$n - 1
$dst = Join-Path $sd "RosterCustom$slot"
if (Test-Path $dst) {
  $bk = Join-Path $sd ("RosterBackups\before_roster_slot$slot" + '_' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
  New-Item -ItemType Directory $bk -Force | Out-Null
  Copy-Item "$dst\*" $bk -Recurse
  Write-Host "Existing roster backed up to $bk"
  Remove-Item $dst -Recurse -Force
}
Copy-Item (Join-Path $PSScriptRoot 'slot') $dst -Recurse
foreach ($f in 'INDEX', 'NAME') {
  $fp = Join-Path $dst $f
  $s = $enc.GetString([IO.File]::ReadAllBytes($fp)).Replace('__SRC__', "RosterCustom$slot")
  [IO.File]::WriteAllBytes($fp, $enc.GetBytes($s))
}
Write-Host "Installed as Custom Roster $n. Start the game and load it from Custom Rosters."
'''
_INSTALL_TXT = r'''NHL 24 PC - __TITLE__
================================
A full custom roster. Close the game first.

Quick way: double-click install-roster.bat, enter your game folder, pick which Custom Roster slot (1-10) to install into.
An existing roster in that slot is backed up first (savedata\RosterBackups).

By hand: copy the 'slot' folder to  <game>\user\home\1000\savedata\CUSA37933\RosterCustomN  (N = 0-9, slot number = roster number - 1)
and change the text __SRC__ to RosterCustomN inside the INDEX and NAME files (a text editor that keeps the file bytes, not Notepad).
'''

def export_package(m, title=''):
    """The saved slot of the open roster as an easy-to-share zip: the slot files + an installer that asks for the game folder and a free
    Custom Roster slot. Only what is on disk is packed, so unsaved edits must be saved first. -> (filename, zip bytes)"""
    import zipfile, datetime, re
    if m.edited: raise ValueError('There are unsaved edits. Save first, then export: the package contains what is saved.')
    src = os.path.join(model.SAVES, m.slot)
    if not os.path.isfile(os.path.join(src, 'DATA')): raise ValueError('slot not found on disk: ' + m.slot)
    today = datetime.date.today().isoformat()
    t = re.sub(r'[^A-Za-z0-9 _.-]+', '', title or '').strip().replace(' ', '-'); t = re.sub('-+', '-', t)
    name = 'NHL24-Roster-' + today + ('-' + t if t else '')
    label = (title.strip() + ' ' if title.strip() else 'Roster ') + today
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for root, _, files in os.walk(src):
            for f in files:
                if f.startswith('.') or '.bak' in f or f.endswith('.dds') or f.endswith('.tmp') or f == 'config.json':
                    continue
                full = os.path.join(root, f); rel = os.path.relpath(full, src).replace(os.sep, '/')
                z.write(full, name + '/slot/' + rel)
        z.writestr(name + '/install-roster.ps1', '\ufeff' + _INSTALL_PS1.replace('__SRC__', m.slot).replace('__TITLE__', label).replace('\n', '\r\n'))
        z.writestr(name + '/install-roster.bat', '@echo off\r\npowershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install-roster.ps1"\r\npause\r\n')
        z.writestr(name + '/INSTALL.txt', _INSTALL_TXT.replace('__SRC__', m.slot).replace('__TITLE__', label).replace('\n', '\r\n'))
    return name + '.zip', buf.getvalue()
