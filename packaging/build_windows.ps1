# Build the one-click Windows package (issue #32, plan item 32).
#
# Run on any Windows machine that has git (and any Python - it is NOT needed in
# the result, the script downloads a pinned embedded CPython):
#   packaging\build_windows.bat
#   (or: powershell -NoProfile -ExecutionPolicy Bypass -File packaging\build_windows.ps1 [-Smoke])
#
# What it does:
#   1. stages the COMMITTED repo tree via `git archive` - untracked files
#      (save files, dfo_cache.json, links.json, RosterBackups, ...) cannot get in;
#   2. strips development-only files (agent docs, tests, CI, issue specs);
#   3. installs the pinned embedded CPython + lz4 + xxhash into the stage;
#   4. writes the packaged run_gui.bat (points at the bundled interpreter);
#   5. runs the #05 data-hygiene check on the stage (check_stage.py);
#   6. zips to packaging\dist\nhl24-roster-editor-v<version>.zip
#      (the version comes from tool/gui/version.py);
#   7. with -Smoke: starts the staged copy on its OWN bundled interpreter and
#      polls /api/meta - the closest automated stand-in for the clean-VM test.
#
# The only network access is the two build-time downloads below (python.org,
# pypa.io) and pip. The shipped app itself only contacts GitHub's releases page,
# for the update notice (switchable in Help) and the Check for updates button.

param(
    [string]$PyEmbed = '3.11.9',
    [switch]$Smoke
)
$ErrorActionPreference = 'Stop'
try { [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12 } catch {}

$root = Split-Path -Parent $PSScriptRoot
$dist = Join-Path $PSScriptRoot 'dist'
New-Item -ItemType Directory -Force -Path $dist | Out-Null

# 1. version: single source of truth is tool/gui/version.py
$ver = (Select-String -Path (Join-Path $root 'tool\gui\version.py') -Pattern "__version__\s*=\s*['""]([^'""]+)['""]").Matches[0].Groups[1].Value
$name = "nhl24-roster-editor-v$ver"
$stage = Join-Path $dist $name
Write-Host "Building $name (embedded Python $PyEmbed) ..."

# 2. clean stage
if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
New-Item -ItemType Directory -Path $stage | Out-Null

# 3. stage exactly what is committed (git archive -> zip -> Expand-Archive)
$tmpZip = Join-Path $dist 'stage.zip'
& git -C $root archive --format=zip -o $tmpZip HEAD
if ($LASTEXITCODE -ne 0) { throw "git archive failed" }
Expand-Archive -Path $tmpZip -DestinationPath $stage -Force
Remove-Item $tmpZip

# 4. strip development-only files out of the stage
foreach ($d in @('.github', '.pytest_cache', '.ruff_cache', 'packaging', 'tests', 'issues', '.qwen')) {
    $p = Join-Path $stage $d
    if (Test-Path $p) { Remove-Item $p -Recurse -Force }
}
foreach ($f in @('AGENTS.md', 'CLAUDE.md', 'FINDINGS_AND_FIX.md', 'GUI_PLAN.md', 'requirements-dev.txt',
                 'ROADMAP.md', 'DATA_POLICY.md', '.gitignore')) {
    $p = Join-Path $stage $f
    if (Test-Path $p) { Remove-Item $p -Force }
}
$docsKeep = @{ 'verification.md' = 1; 'offseason.md' = 1; 'leagues.md' = 1 }
foreach ($f in (Get-ChildItem (Join-Path $stage 'docs') -File).Name) {
    if (-not $docsKeep.Contains($f)) { Remove-Item (Join-Path (Join-Path $stage 'docs') $f) -Force }
}

# 5. pinned embedded CPython (the user gets the interpreter inside the zip)
$pyDir = Join-Path $stage 'python'
$pyZip = Join-Path $dist ("python-$PyEmbed-embed-amd64.zip")
if (-not (Test-Path $pyZip)) {
    Write-Host "Downloading embedded Python $PyEmbed ..."
    Invoke-WebRequest -Uri "https://www.python.org/ftp/python/$PyEmbed/python-$PyEmbed-embed-amd64.zip" -OutFile $pyZip
}
Expand-Archive -Path $pyZip -DestinationPath $pyDir -Force
# the embedded layout ignores site-packages by default: enable site + add Lib\site-packages
$parts = $PyEmbed -split '\.'
$pth = Join-Path $pyDir ("python$($parts[0])$($parts[1])._pth")   # 3.11.9 -> python311._pth
$lines = (Get-Content $pth) | ForEach-Object { if ($_ -match '^\s*#\s*import site') { 'import site' } else { $_ } }
$lines += 'Lib\site-packages'
Set-Content -Path $pth -Value $lines
$py = Join-Path $pyDir 'python.exe'
$gp = Join-Path $dist 'get-pip.py'
if (-not (Test-Path $gp)) {
    Write-Host 'Downloading get-pip.py ...'
    Invoke-WebRequest -Uri 'https://bootstrap.pypa.io/get-pip.py' -OutFile $gp
}
& $py $gp --no-warn-script-location
if ($LASTEXITCODE -ne 0) { throw 'get-pip.py failed' }
& $py -m pip install --no-warn-script-location lz4 xxhash
if ($LASTEXITCODE -ne 0) { throw 'pip install lz4 xxhash failed' }

# 6. the packaged launcher: same as the dev one, but points at the bundled interpreter
$bat = @(
    '@echo off',
    'rem NHL 24 Roster Editor (one-click package) - starts the editor and opens your browser.',
    'rem No Python installation needed: the interpreter lives in the python\ folder.',
    'cd /d "%~dp0"',
    'python\python.exe tool\gui\server.py',
    'pause'
)
Set-Content -Path (Join-Path $stage 'run_gui.bat') -Value $bat -Encoding ascii

# 7. the #05 hygiene gate on the final stage (fails the build on any EA data;
#    the 5 MB cap is waived for the bundled interpreter's own files only)
& $py (Join-Path $PSScriptRoot 'check_stage.py') $stage python/
if ($LASTEXITCODE -ne 0) { throw 'data hygiene check failed - refusing to ship' }

# 8. zip (single top-level folder inside)
$zip = Join-Path $dist "$name.zip"
if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path $stage -DestinationPath $zip
Write-Host "Done: $zip"

# 9. optional smoke test: the staged copy, on its OWN bundled interpreter
if ($Smoke) {
    Write-Host 'Smoke test: starting the staged package on its bundled interpreter ...'
    $p = Start-Process -FilePath $py -ArgumentList 'tool\gui\server.py' -WorkingDirectory $stage -PassThru -WindowStyle Hidden
    $r = $null
    for ($i = 0; $i -lt 40; $i++) {
        Start-Sleep -Milliseconds 500
        try { $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8765/api/meta' -UseBasicParsing -TimeoutSec 2; break } catch { }
    }
    Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
    if ($null -eq $r) { throw 'smoke test failed: the staged package did not answer on 127.0.0.1:8765 (is another copy of the editor running?)' }
    $j = ($r.Content | ConvertFrom-Json)
    Write-Host ("Smoke OK: /api/meta answered, tool version " + $j.version)
}
