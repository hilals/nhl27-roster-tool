"""Share the saved slot of an edited roster as an installable zip (issue #3: moved from ops.py).

NHL 27 (PS5 through Faceoff): a slot is <Faceoff folder>\\_SaveData\\PPSA34063\\RosterCustomN. The package holds only
DATA, INDEX and NAME; the installer writes them into a slot the game has already created and keeps that slot's own
sce_sys, the same rule as copying a roster into another slot (docs/ps5-save-slots.md)."""
import os, io
import model

_SLOT_FILES = ('DATA', 'INDEX', 'NAME')

_INSTALL_PS1 = r'''param([string]$Game)
$enc = [Text.Encoding]::GetEncoding(28591)
Write-Host "NHL 27 - Roster install (__TITLE__)"
Write-Host "Close the game first."
if (-not $Game) { $Game = Read-Host 'Faceoff folder (the one that contains "_SaveData"), e.g. D:\Games\PS5\NHL 27\Faceoff-v0.40.0' }
$Game = $Game.Trim('"').TrimEnd('\')
$sd = $null
foreach ($c in (Join-Path $Game '_SaveData\__TITLE_ID__'), (Join-Path $Game '__TITLE_ID__'), $Game) {
  if ((Split-Path $c -Leaf) -eq '__TITLE_ID__' -and (Test-Path $c)) { $sd = $c; break }
}
if (-not $sd) { Write-Host "Could not find _SaveData\__TITLE_ID__ in $Game"; exit 1 }
Write-Host ""
$ok = @()
for ($i = 0; $i -le 9; $i++) {
  $p = Join-Path $sd "RosterCustom$i"
  if (Test-Path (Join-Path $p 'sce_sys\param.bin')) {
    $ok += ($i + 1)
    Write-Host ("  Custom Roster {0}: IN USE (will be backed up and replaced)" -f ($i + 1))
  } else {
    Write-Host ("  Custom Roster {0}: not created yet (save a roster there in NHL 27 first)" -f ($i + 1))
  }
}
if (-not $ok) { Write-Host "`nNo Custom Roster exists yet. Save a roster to a Custom Roster slot in NHL 27 first."; exit 1 }
$n = Read-Host "`nInstall into which Custom Roster number?"
if ($n -notmatch '^(10|[1-9])$' -or $ok -notcontains [int]$n) { Write-Host ('Enter one of: ' + ($ok -join ', ')); exit 1 }
$slot = [int]$n - 1
$dst = Join-Path $sd "RosterCustom$slot"
$bk = Join-Path (Split-Path (Split-Path $sd)) ("RosterBackups\before_roster_slot$slot" + '_' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
New-Item -ItemType Directory $bk -Force | Out-Null
Copy-Item "$dst\*" $bk -Recurse
Write-Host "Existing roster backed up to $bk"
foreach ($f in 'DATA', 'INDEX', 'NAME') {
  Copy-Item (Join-Path $PSScriptRoot "slot\$f") (Join-Path $dst $f) -Force
}
foreach ($f in 'INDEX', 'NAME') {
  $fp = Join-Path $dst $f
  $s = $enc.GetString([IO.File]::ReadAllBytes($fp)).Replace('__SRC__', "RosterCustom$slot")
  [IO.File]::WriteAllBytes($fp, $enc.GetBytes($s))
}
Write-Host "Installed as Custom Roster $n. Start the game and load it from Custom Rosters."
'''
_INSTALL_TXT = r'''NHL 27 - __TITLE__
================================
A full custom roster for NHL 27 (PS5 saves through Faceoff). Close the game first.

The roster goes into a Custom Roster slot the game has already created: if the slot you want is empty, save any
roster to it in NHL 27 once first.

Quick way: double-click install-roster.bat, enter your Faceoff folder (the one that contains _SaveData), pick which
Custom Roster to replace. The roster that was there is backed up first (<Faceoff folder>\RosterBackups).

By hand: copy DATA, INDEX and NAME from the 'slot' folder into  <Faceoff folder>\_SaveData\__TITLE_ID__\RosterCustomN
(N = roster number - 1; leave that folder's sce_sys as it is) and change the text __SRC__ to RosterCustomN inside the
INDEX and NAME files (a text editor that keeps the file bytes, not Notepad).
'''

def export_package(m, title=''):
    """The saved slot of the open roster as an easy-to-share zip: the slot files + an installer that asks for the Faceoff
    folder and a Custom Roster slot. Only what is on disk is packed, so unsaved edits must be saved first. -> (filename, zip bytes)"""
    import zipfile, datetime, re
    if m.edited: raise ValueError('There are unsaved edits. Save first, then export: the package contains what is saved.')
    src = os.path.join(model.SAVES, m.slot)
    if not os.path.isfile(os.path.join(src, 'DATA')): raise ValueError('slot not found on disk: ' + m.slot)
    today = datetime.date.today().isoformat()
    t = re.sub(r'[^A-Za-z0-9 _.-]+', '', title or '').strip().replace(' ', '-'); t = re.sub('-+', '-', t)
    name = 'NHL27-Roster-' + today + ('-' + t if t else '')
    label = (title.strip() + ' ' if title.strip() else 'Roster ') + today
    fill = lambda s: s.replace('__SRC__', m.slot).replace('__TITLE__', label).replace('__TITLE_ID__', model.TITLE_ID).replace('\n', '\r\n')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for f in _SLOT_FILES:
            full = os.path.join(src, f)
            if os.path.isfile(full): z.write(full, name + '/slot/' + f)
        z.writestr(name + '/install-roster.ps1', '\ufeff' + fill(_INSTALL_PS1))
        z.writestr(name + '/install-roster.bat', '@echo off\r\npowershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install-roster.ps1"\r\npause\r\n')
        z.writestr(name + '/INSTALL.txt', fill(_INSTALL_TXT))
    return name + '.zip', buf.getvalue()
