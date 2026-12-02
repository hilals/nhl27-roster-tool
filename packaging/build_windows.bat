@echo off
rem One-click Windows package builder (issue #32) - see build_windows.ps1.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build_windows.ps1" %*
